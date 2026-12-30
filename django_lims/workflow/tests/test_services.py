from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, close_old_connections, connection, connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature

from .. import services
from ..models import Assay, AuditEvent, Sample

FIELDS = {"sample_type": "RNA", "project": "Synthetic screen"}


class ServiceTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user("operator")

    def test_audit_failure_rolls_back_new_record_and_state_change(self):
        sample = services.register_sample(self.actor, code="RNA-001", **FIELDS)
        with patch.object(AuditEvent.objects, "create", side_effect=IntegrityError):
            with self.assertRaises(IntegrityError):
                services.register_assay(self.actor, sample.pk, method="RNA-seq")
            with self.assertRaises(IntegrityError):
                services.transition_sample(self.actor, sample.pk, "processing")
        sample.refresh_from_db()
        self.assertEqual(sample.status, "received")
        self.assertFalse(Assay.objects.exists())
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_database_constraints(self):
        sample = services.register_sample(self.actor, code="RNA-001", **FIELDS)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Sample.objects.filter(pk=sample.pk).update(status="unknown")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Sample.objects.create(code="RNA-001", **FIELDS)
        self.assertEqual(Sample.objects.get(pk=sample.pk).status, "received")

    def test_demo_role_and_seed_commands(self):
        call_command("setup_lims_roles", verbosity=0)
        call_command("setup_lims_roles", verbosity=0)
        self.assertEqual(Group.objects.count(), 2)
        with self.assertRaises(CommandError):
            call_command("seed_lims_demo", actor="operator", verbosity=0)
        self.actor.groups.add(Group.objects.get(name="Lab Operators"))
        call_command("seed_lims_demo", actor="operator", verbosity=0)
        self.assertEqual(Sample.objects.count(), 2)
        self.assertEqual(AuditEvent.objects.count(), 9)
        with self.assertRaises(CommandError):
            call_command("seed_lims_demo", actor="operator", verbosity=0)


class ConcurrencyTests(TransactionTestCase):
    def race(self, *operations):
        barrier = Barrier(len(operations))

        def run(operation):
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                operation()
                return "accepted"
            except services.WorkflowConflict:
                return "conflict"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as executor:
            return list(executor.map(run, operations))

    @skipUnlessDBFeature("has_select_for_update")
    def test_parent_lock_serializes_archive_and_assay_registration(self):
        self.assertEqual(connection.vendor, "postgresql")
        actor = get_user_model().objects.create_user("operator")
        sample = services.register_sample(actor, code="RNA-001", **FIELDS)
        results = self.race(
            lambda: services.transition_sample(actor, sample.pk, "archived"),
            lambda: services.register_assay(actor, sample.pk, method="RNA-seq"),
        )
        self.assertCountEqual(results, ["accepted", "conflict"])
        sample.refresh_from_db()
        self.assertEqual(sample.status == "archived", not sample.assays.exists())
        self.assertEqual(AuditEvent.objects.filter(sample=sample).count(), 2)

    @skipUnlessDBFeature("has_select_for_update")
    def test_parallel_assay_start_records_one_successful_transition(self):
        actor = get_user_model().objects.create_user("operator")
        sample = services.register_sample(actor, code="RNA-001", **FIELDS)
        services.transition_sample(actor, sample.pk, "processing")
        assay = services.register_assay(actor, sample.pk, method="RNA-seq")
        results = self.race(
            lambda: services.transition_assay(actor, assay.pk, "running"),
            lambda: services.transition_assay(actor, assay.pk, "running"),
        )
        self.assertCountEqual(results, ["accepted", "conflict"])
        self.assertEqual(Assay.objects.get(pk=assay.pk).status, "running")
        self.assertEqual(AuditEvent.objects.filter(assay=assay, next_status="running").count(), 1)
