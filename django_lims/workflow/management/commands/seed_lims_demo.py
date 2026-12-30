from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ... import services
from ...models import Sample


class Command(BaseCommand):
    help = "Put synthetic demonstration samples and assays in an empty Django LIMS database."

    def add_arguments(self, parser):
        parser.add_argument("--actor", required=True, help="Existing LabFlow user to attribute demo events to")

    @transaction.atomic
    def handle(self, *args, **options):
        users = get_user_model()
        try:
            actor = users.objects.get_by_natural_key(options["actor"])
        except users.DoesNotExist as error:
            raise CommandError("Demo actor does not exist.") from error
        required = ("workflow.add_sample", "workflow.change_sample", "workflow.add_assay", "workflow.change_assay")
        if not actor.has_perms(required):
            raise CommandError("The actor needs the Lab Operators permissions.")
        if Sample.objects.exists():
            raise CommandError("Seed an empty Django LIMS database.")
        for code in ("DEMO-RNA-001", "DEMO-RNA-002"):
            sample = services.register_sample(actor, code=code, sample_type="RNA", project="Synthetic workflow")
            assay = services.register_assay(actor, sample.id, method="RNA-seq")
            services.transition_sample(actor, sample.id, "processing")
            if code == "DEMO-RNA-001":
                services.transition_assay(actor, assay.id, "running")
                services.transition_assay(actor, assay.id, "completed")
                services.transition_sample(actor, sample.id, "analyzed")
        self.stdout.write(self.style.SUCCESS("Created synthetic research samples."))
