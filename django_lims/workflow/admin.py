from django.contrib import admin

from .models import Assay, AuditEvent, Sample


class ReadOnlyWorkflowAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Sample)
class SampleAdmin(ReadOnlyWorkflowAdmin):
    list_display = ("code", "sample_type", "project", "status", "created_at")
    list_filter = ("status", "sample_type")
    search_fields = ("code", "project")


@admin.register(Assay)
class AssayAdmin(ReadOnlyWorkflowAdmin):
    list_display = ("method", "sample", "status", "created_at")
    list_filter = ("status", "method")
    list_select_related = ("sample",)
    search_fields = ("sample__code",)


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyWorkflowAdmin):
    list_display = ("occurred_at", "actor_label", "sample", "assay", "action",
                    "previous_status", "next_status")
    list_filter = ("action", "occurred_at")
    list_select_related = ("sample", "assay")
    search_fields = ("actor_label", "sample__code")


admin.site.site_header = "LabFlow research administration"
