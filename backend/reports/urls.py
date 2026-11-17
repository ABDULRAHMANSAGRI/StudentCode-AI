
from django.urls import path

from .views import (
    generate_analysis_pdf,
    generate_project_assessment_pdf,
)

urlpatterns = [
    path(
        "pdf/",
        generate_analysis_pdf,
        name="generate_analysis_pdf",
    ),

    path(
        "project/<int:project_id>/pdf/",
        generate_project_assessment_pdf,
        name="generate_project_assessment_pdf",
    ),
]
