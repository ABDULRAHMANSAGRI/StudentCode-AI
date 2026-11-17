
from django.db import models


class StudentProject(models.Model):
    PROJECT_TYPES = [
        ("python", "Python"),
        ("django", "Django"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    project_type = models.CharField(
        max_length=20,
        choices=PROJECT_TYPES,
        default="python",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class ProjectAssessment(models.Model):
    project = models.ForeignKey(
        StudentProject,
        on_delete=models.CASCADE,
        related_name="assessments",
    )

    assessment_type = models.CharField(max_length=50)
    status = models.CharField(max_length=20, default="pending")

    structure_report = models.JSONField(default=dict, blank=True)
    code_review = models.JSONField(default=dict, blank=True)
    improvement_suggestions = models.JSONField(default=list, blank=True)
    technical_explanation = models.TextField(blank=True)
    project_summary = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.project.title} - {self.assessment_type}"
