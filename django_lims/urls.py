from django.contrib import admin
from django.urls import include, path

from .workflow import api, views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("admin/", admin.site.urls),
    path("accounts/", include("rest_framework.urls")),
    path("api/v1/samples/", api.SampleList.as_view(), name="sample-list"),
    path("api/v1/samples/<uuid:pk>/", api.SampleDetail.as_view(), name="sample-detail"),
    path("api/v1/samples/<uuid:pk>/transition/", api.SampleTransition.as_view(), name="sample-transition"),
    path("api/v1/assays/", api.AssayList.as_view(), name="assay-list"),
    path("api/v1/assays/<uuid:pk>/", api.AssayDetail.as_view(), name="assay-detail"),
    path("api/v1/assays/<uuid:pk>/transition/", api.AssayTransition.as_view(), name="assay-transition"),
    path("api/v1/audit-events/", api.AuditEventList.as_view(), name="audit-event-list"),
]
