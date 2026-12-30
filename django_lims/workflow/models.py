"""ORM schema for the Django research workflow."""

from uuid import uuid4

from django.conf import settings
from django.db import models

from lab.store import ASSAY_STATES, METHODS, SAMPLE_STATES, SAMPLE_TYPES


class Sample(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    code = models.CharField(max_length=32, unique=True)
    sample_type = models.CharField(max_length=20, choices=[(kind, kind) for kind in sorted(SAMPLE_TYPES)])
    project = models.CharField(max_length=120)
    status = models.CharField(max_length=12, default="received",
                              choices=[(state, state.title()) for state in SAMPLE_STATES])
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [models.CheckConstraint(condition=models.Q(status__in=tuple(SAMPLE_STATES)),
                                              name="workflow_sample_status_valid")]

    def __str__(self):
        return self.code


class Assay(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    sample = models.ForeignKey(Sample, on_delete=models.PROTECT, related_name="assays")
    method = models.CharField(max_length=20, choices=[(method, method) for method in sorted(METHODS)])
    status = models.CharField(max_length=12, default="pending",
                              choices=[(state, state.title()) for state in ASSAY_STATES])
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [models.CheckConstraint(condition=models.Q(status__in=tuple(ASSAY_STATES)),
                                              name="workflow_assay_status_valid")]
        indexes = [models.Index(fields=["sample", "status"], name="workflow_assay_sample_status")]

    def __str__(self):
        return self.method


class AuditEvent(models.Model):
    class Action(models.TextChoices):
        REGISTERED = "registered", "Registered"
        TRANSITIONED = "transitioned", "Transitioned"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    actor_label = models.CharField(max_length=150)
    sample = models.ForeignKey(Sample, on_delete=models.PROTECT, related_name="audit_events")
    assay = models.ForeignKey(Assay, on_delete=models.PROTECT, related_name="audit_events",
                              blank=True, null=True)
    action = models.CharField(max_length=12, choices=Action.choices)
    previous_status = models.CharField(max_length=12, blank=True)
    next_status = models.CharField(max_length=12)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        default_permissions = ("view",)
