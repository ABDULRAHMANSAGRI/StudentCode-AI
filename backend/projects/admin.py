
from django.contrib import admin
from .models import StudentProject, ProjectAssessment


@admin.register(StudentProject)
class StudentProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "project_type", "created_at")
    search_fields = ("title", "description")
    list_filter = ("project_type", "created_at")


@admin.register(ProjectAssessment)
class ProjectAssessmentAdmin(admin.ModelAdmin):
    list_display = (
        "project",
        "assessment_type",
        "status",
        "created_at",
    )
    list_filter = ("status", "assessment_type")
