from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

ROLES = {
    "Lab Operators": ("view_sample", "add_sample", "change_sample",
                      "view_assay", "add_assay", "change_assay"),
    "Lab Auditors": ("view_sample", "view_assay", "view_auditevent"),
}


class Command(BaseCommand):
    help = "Create or update the two LabFlow prototype permission groups."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, codenames in ROLES.items():
            group, _ = Group.objects.get_or_create(name=name)
            permissions = Permission.objects.filter(content_type__app_label="workflow", codename__in=codenames)
            group.permissions.set(permissions)
            self.stdout.write(f"Configured {name}.")
