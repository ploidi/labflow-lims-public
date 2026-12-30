from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from ..models import AuditEvent, Sample

SAMPLES = reverse("sample-list")
ASSAYS = reverse("assay-list")
AUDIT = reverse("audit-event-list")
SAMPLE_INPUT = {"code": "rna-001", "sample_type": "RNA", "project": "Synthetic screen"}


class WorkflowApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_lims_roles", verbosity=0)
        users = get_user_model()
        cls.operator = users.objects.create_user("operator", is_staff=True)
        cls.auditor = users.objects.create_user("auditor", is_staff=True)
        cls.unassigned = users.objects.create_user("unassigned")
        cls.operator.groups.add(Group.objects.get(name="Lab Operators"))
        cls.auditor.groups.add(Group.objects.get(name="Lab Auditors"))

    def setUp(self):
        self.api = APIClient()

    def as_user(self, user):
        self.api.force_login(user)

    def change(self, model, record_id, status):
        return self.api.post(reverse(f"{model}-transition", args=[record_id]), {"status": status}, format="json")

    def create_sample(self, **overrides):
        return self.api.post(SAMPLES, SAMPLE_INPUT | overrides, format="json")

    def create_assay(self, sample_id, **overrides):
        return self.api.post(ASSAYS, {"sample_id": sample_id, "method": "RNA-seq"} | overrides, format="json")

    def test_anonymous_and_unassigned_users_cannot_read_or_write(self):
        self.assertEqual(self.api.get(reverse("dashboard")).status_code, 302)
        for user in (None, self.unassigned):
            if user:
                self.as_user(user)
            for endpoint in (SAMPLES, ASSAYS, AUDIT):
                self.assertEqual(self.api.get(endpoint).status_code, 403)
            self.assertEqual(self.create_sample().status_code, 403)
        self.assertEqual(self.api.get(reverse("dashboard")).status_code, 403)

    def test_auditor_can_read_and_operator_can_mutate(self):
        self.as_user(self.operator)
        sample = self.create_sample().json()
        self.assertEqual(self.api.get(AUDIT).status_code, 403)
        self.assertNotContains(self.api.get(reverse("dashboard")), "Audit API")

        self.as_user(self.auditor)
        self.assertEqual(self.api.get(SAMPLES).json()["count"], 1)
        self.assertEqual(self.api.get(ASSAYS).status_code, 200)
        self.assertEqual(self.api.get(AUDIT).json()["results"][0]["actor_label"], "operator")
        self.assertEqual(self.create_sample(code="RNA-002").status_code, 403)
        self.assertEqual(self.create_assay(sample["id"]).status_code, 403)
        self.assertEqual(self.change("sample", sample["id"], "processing").status_code, 403)

    def test_invalid_and_duplicate_input_does_not_generate_events(self):
        self.as_user(self.operator)
        for invalid in (
            {"code": "a"}, {"code": "α12"}, {"sample_type": "Unknown"},
            {"project": "   "}, {"notes": "a" * 501},
        ):
            self.assertEqual(self.create_sample(**invalid).status_code, 400)
        sample = self.create_sample(status="archived")
        self.assertEqual(sample.status_code, 201)
        self.assertEqual(sample.json()["code"], "RNA-001")
        self.assertEqual(sample.json()["status"], "received")
        self.assertEqual(self.create_sample(code="RNA-001").status_code, 409)
        self.assertEqual(self.create_assay("bad-id").status_code, 400)
        self.assertEqual(self.create_assay("11111111-2222-4333-8444-555555555555").status_code, 404)
        self.assertEqual(self.change("sample", sample.json()["id"], "invented").status_code, 400)
        self.assertEqual(AuditEvent.objects.count(), 1)

    def test_full_workflow_and_audit(self):
        self.as_user(self.operator)
        sample = self.create_sample().json()["id"]
        assay_response = self.create_assay(sample, status="running")
        self.assertEqual(assay_response.status_code, 201)
        self.assertEqual(assay_response.json()["status"], "pending")
        self.assertEqual(assay_response.json()["sample_code"], "RNA-001")
        assay = assay_response.json()["id"]
        self.assertEqual(self.change("assay", assay, "running").status_code, 409)
        self.assertEqual(self.change("sample", sample, "archived").status_code, 409)
        self.assertEqual(self.change("sample", sample, "processing").status_code, 200)
        self.assertEqual(self.change("sample", sample, "analyzed").status_code, 409)
        self.assertEqual(self.change("assay", assay, "running").status_code, 200)
        self.assertEqual(self.change("assay", assay, "completed").status_code, 200)
        self.assertEqual(self.change("sample", sample, "analyzed").status_code, 200)
        self.assertEqual(self.create_assay(sample).status_code, 409)
        self.assertEqual(self.change("sample", sample, "archived").status_code, 200)
        self.assertEqual(self.change("sample", sample, "processing").status_code, 409)
        self.assertEqual(self.change("assay", assay, "failed").status_code, 409)
        self.assertEqual(self.api.delete(reverse("sample-detail", args=[sample])).status_code, 403)
        events = AuditEvent.objects.order_by("id")
        self.assertEqual(list(events.values_list("next_status", flat=True)),
                         ["received", "pending", "processing", "running", "completed", "analyzed", "archived"])
        self.assertEqual(events[3].previous_status, "pending")
        self.assertEqual(events[3].actor_id, self.operator.pk)
        self.assertEqual(str(events[3].assay_id), assay)

    def test_failed_assay_does_not_qualify_sample_for_analysis(self):
        self.as_user(self.operator)
        sample = self.create_sample().json()["id"]
        assay = self.create_assay(sample).json()["id"]
        self.change("sample", sample, "processing")
        self.assertEqual(self.change("assay", assay, "running").status_code, 200)
        self.assertEqual(self.change("assay", assay, "failed").status_code, 200)
        self.assertIn("At least one completed assay", self.change("sample", sample, "analyzed").json()["detail"])
        self.assertEqual(self.change("sample", sample, "archived").status_code, 200)

    def test_dashboard_and_admin(self):
        self.as_user(self.operator)
        sample = self.create_sample(project="<b>Synthetic</b>").json()
        self.assertContains(self.api.get(reverse("dashboard")), "&lt;b&gt;Synthetic&lt;/b&gt;")
        self.assertContains(self.api.get(reverse("dashboard")), "Change status")
        self.assertContains(self.api.get(reverse("admin:workflow_sample_changelist")), "RNA-001")
        admin_url = reverse("admin:workflow_sample_change", args=[sample["id"]])
        self.assertEqual(self.api.get(admin_url).status_code, 200)
        self.assertEqual(self.api.post(admin_url, {"status": "archived"}).status_code, 403)
        self.assertEqual(self.api.get(reverse("admin:workflow_sample_add")).status_code, 403)
        self.assertEqual(Sample.objects.get(pk=sample["id"]).status, "received")

        self.as_user(self.auditor)
        self.assertContains(self.api.get(reverse("dashboard")), "Audit API")
        self.assertNotContains(self.api.get(reverse("dashboard")), "Change status")
        self.assertContains(self.api.get(reverse("admin:workflow_auditevent_changelist")), "operator")

    def test_session_mutation_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.operator)
        self.assertEqual(client.post(SAMPLES, SAMPLE_INPUT, format="json").status_code, 403)
        client.get(reverse("dashboard"))
        csrf = client.cookies["csrftoken"].value
        self.assertEqual(client.post(SAMPLES, SAMPLE_INPUT, format="json", HTTP_X_CSRFTOKEN=csrf).status_code, 201)
