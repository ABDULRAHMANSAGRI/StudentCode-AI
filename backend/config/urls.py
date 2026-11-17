
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),

    path("api/", include("chat.urls")),

    path("api/analyze/", include("analysis.urls")),

    path("api/profile/", include("profiling.urls")),

    path("api/projects/", include("projects.urls")),

    path("api/reports/", include("reports.urls")),
]
