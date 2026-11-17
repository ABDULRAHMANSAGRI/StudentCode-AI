
from django.contrib import admin
from .models import GeneratedReport


@admin.register(GeneratedReport)
class GeneratedReportAdmin(admin.ModelAdmin):

    list_display = (
        "title",
        "report_type",
        "project",
        "created_at",
    )

    list_filter = (
        "report_type",
        "created_at",
    )

    search_fields = (
        "title",
        "project__title",
    )

    readonly_fields = ("created_at",)
