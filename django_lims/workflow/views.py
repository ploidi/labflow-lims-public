from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render

from .models import Assay, Sample


@login_required
@permission_required(("workflow.view_sample", "workflow.view_assay"), raise_exception=True)
def dashboard(request):
    return render(request, "workflow/dashboard.html", {
        "samples": Sample.objects.all()[:20],
        "assays": Assay.objects.select_related("sample")[:20],
    })
