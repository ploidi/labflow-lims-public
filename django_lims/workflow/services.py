"""Workflow commands shared by API writes and demo setup."""

from django.db import transaction

from lab.store import ASSAY_STATES, SAMPLE_STATES

from .models import Assay, AuditEvent, Sample


class WorkflowConflict(Exception):
    """The requested operation conflicts with the current workflow state."""


def record_event(actor, sample, action, status, *, assay=None, previous=""):
    AuditEvent.objects.create(
        actor=actor, actor_label=actor.get_username(), sample=sample, assay=assay,
        action=action, previous_status=previous, next_status=status,
    )


@transaction.atomic
def register_sample(actor, *, code, sample_type, project, notes=""):
    sample, created = Sample.objects.get_or_create(
        code=code.upper(),
        defaults={"sample_type": sample_type, "project": project, "notes": notes},
    )
    if not created:
        raise WorkflowConflict("Sample code already exists.")
    record_event(actor, sample, AuditEvent.Action.REGISTERED, sample.status)
    return sample


@transaction.atomic
def register_assay(actor, sample_id, *, method, notes=""):
    sample = Sample.objects.select_for_update().get(pk=sample_id)
    if sample.status not in ("received", "processing"):
        raise WorkflowConflict("Only received or processing samples can receive new assays.")
    assay = Assay.objects.create(sample=sample, method=method, notes=notes)
    record_event(actor, sample, AuditEvent.Action.REGISTERED, assay.status, assay=assay)
    return assay


def check_transition(state, target, transitions):
    if target not in transitions[state]:
        raise WorkflowConflict(f"Cannot change {state} to {target}.")


@transaction.atomic
def transition_sample(actor, sample_id, target):
    sample = Sample.objects.select_for_update().get(pk=sample_id)
    previous = sample.status
    check_transition(previous, target, SAMPLE_STATES)
    if target in ("analyzed", "archived"):
        if sample.assays.filter(status__in=("pending", "running")).exists():
            raise WorkflowConflict("Complete or fail active assays first.")
        if target == "analyzed" and not sample.assays.filter(status="completed").exists():
            raise WorkflowConflict("At least one completed assay is required before analysis.")
    sample.status = target
    sample.save(update_fields=["status"])
    record_event(actor, sample, AuditEvent.Action.TRANSITIONED, target, previous=previous)
    return sample


@transaction.atomic
def transition_assay(actor, assay_id, target):
    sample_id = Assay.objects.values_list("sample_id", flat=True).get(pk=assay_id)
    sample = Sample.objects.select_for_update().get(pk=sample_id)
    assay = Assay.objects.select_for_update().get(pk=assay_id)
    previous = assay.status
    check_transition(previous, target, ASSAY_STATES)
    if target == "running" and sample.status != "processing":
        raise WorkflowConflict("Move the sample to processing before starting an assay.")
    assay.status = target
    assay.save(update_fields=["status"])
    record_event(actor, sample, AuditEvent.Action.TRANSITIONED, target, assay=assay, previous=previous)
    return assay
