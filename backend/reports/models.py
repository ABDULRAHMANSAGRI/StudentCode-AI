
from django.db import models


class GeneratedReport(models.Model):

    REPORT_TYPES = [
        ("code_analysis", "Code Analysis"),
        ("project_assessment", "Project Assessment"),
    ]

    title = models.CharField(max_length=200)

    report_type = models.CharField(
        max_length=30,
        choices=REPORT_TYPES,
    )

    project = models.ForeignKey(
        "projects.StudentProject",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )

    content = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} - {self.report_type}"
