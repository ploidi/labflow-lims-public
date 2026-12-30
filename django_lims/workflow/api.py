"""Session-authenticated HTTP interface for the laboratory workflow."""

import re

from django.http import Http404
from rest_framework import generics, permissions, serializers
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

from lab.store import ASSAY_STATES, SAMPLE_STATES

from . import services
from .models import Assay, AuditEvent, Sample


class Conflict(APIException):
    status_code = 409
    default_code = "workflow_conflict"


def workflow_exception_handler(exc, context):
    if isinstance(exc, services.WorkflowConflict):
        exc = Conflict(str(exc))
    elif isinstance(exc, (Sample.DoesNotExist, Assay.DoesNotExist)):
        exc = Http404("Workflow record not found.")
    return exception_handler(exc, context)


class ModelPermissions(permissions.DjangoModelPermissions):
    perms_map = permissions.DjangoModelPermissions.perms_map | {
        method: ["%(app_label)s.view_%(model_name)s"] for method in ("GET", "HEAD", "OPTIONS")
    }


class TransitionPermissions(ModelPermissions):
    perms_map = ModelPermissions.perms_map | {"POST": ["%(app_label)s.change_%(model_name)s"]}


class SampleSerializer(serializers.ModelSerializer):
    code = serializers.CharField(max_length=32)

    class Meta:
        model = Sample
        fields = ("id", "code", "sample_type", "project", "status", "notes", "created_at")
        read_only_fields = ("id", "status", "created_at")

    def validate_code(self, value):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,31}", value):
            raise serializers.ValidationError("Use a 2–32 character research sample code.")
        return value

    def create(self, validated_data):
        return services.register_sample(self.context["request"].user, **validated_data)


class AssaySerializer(serializers.ModelSerializer):
    sample_id = serializers.UUIDField()
    sample_code = serializers.CharField(source="sample.code", read_only=True)

    class Meta:
        model = Assay
        fields = ("id", "sample_id", "sample_code", "method", "status", "notes", "created_at")
        read_only_fields = ("id", "status", "created_at")

    def create(self, validated_data):
        return services.register_assay(self.context["request"].user, **validated_data)


class SampleTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=tuple(SAMPLE_STATES))


class AssayTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=tuple(ASSAY_STATES))


class AuditEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditEvent
        fields = ("id", "actor_label", "sample_id", "assay_id", "action",
                  "previous_status", "next_status", "occurred_at")


class SampleList(generics.ListCreateAPIView):
    queryset = Sample.objects.all()
    serializer_class = SampleSerializer
    permission_classes = [ModelPermissions]


class SampleDetail(generics.RetrieveAPIView):
    queryset = Sample.objects.all()
    serializer_class = SampleSerializer
    permission_classes = [ModelPermissions]


class AssayList(generics.ListCreateAPIView):
    queryset = Assay.objects.select_related("sample")
    serializer_class = AssaySerializer
    permission_classes = [ModelPermissions]


class AssayDetail(generics.RetrieveAPIView):
    queryset = Assay.objects.select_related("sample")
    serializer_class = AssaySerializer
    permission_classes = [ModelPermissions]


class SampleTransition(generics.GenericAPIView):
    queryset = Sample.objects.all()
    serializer_class = SampleTransitionSerializer
    permission_classes = [TransitionPermissions]

    def post(self, request, pk):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        sample = services.transition_sample(request.user, pk, form.validated_data["status"])
        return Response(SampleSerializer(sample).data)


class AssayTransition(generics.GenericAPIView):
    queryset = Assay.objects.all()
    serializer_class = AssayTransitionSerializer
    permission_classes = [TransitionPermissions]

    def post(self, request, pk):
        form = self.get_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        assay = services.transition_assay(request.user, pk, form.validated_data["status"])
        return Response(AssaySerializer(assay).data)


class AuditEventList(generics.ListAPIView):
    queryset = AuditEvent.objects.all()
    serializer_class = AuditEventSerializer
    permission_classes = [ModelPermissions]
