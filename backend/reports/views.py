
import json
import re
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Preformatted,
)

from .models import GeneratedReport
from projects.models import StudentProject, ProjectAssessment


def safe_text(value):
    """Convert a value into safe printable text."""

    if value is None:
        return "Not provided"

    if isinstance(value, (dict, list)):
        return json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    return str(value)


def create_pdf(title, sections):
    """Create a PDF document using ReportLab."""

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=19,
        leading=24,
        spaceAfter=18,
    )

    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        spaceBefore=12,
        spaceAfter=7,
    )

    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["BodyText"],
        fontSize=9,
        leading=14,
        spaceAfter=6,
    )

    code_style = ParagraphStyle(
        "ReportCode",
        parent=styles["Code"],
        fontName="Courier",
        fontSize=7,
        leading=9,
        leftIndent=5,
        rightIndent=5,
    )

    story = []

    story.append(Paragraph(escape(title), title_style))
    story.append(
        Paragraph(
            "StudentCode AI - Technical Analysis Report",
            body_style,
        )
    )
    story.append(Spacer(1, 10))

    for heading, content in sections:

        story.append(
            Paragraph(escape(str(heading)), heading_style)
        )

        if content is None or content == "":
            content = "Not available."

        if isinstance(content, list):
            if not content:
                story.append(
                    Paragraph("No items reported.", body_style)
                )

            for item in content:
                if isinstance(item, dict):
                    text = json.dumps(
                        item,
                        ensure_ascii=False,
                        default=str,
                    )
                else:
                    text = str(item)

                story.append(
                    Paragraph(
                        "&#8226; " + escape(text),
                        body_style,
                    )
                )

        elif isinstance(content, dict):
            formatted = json.dumps(
                content,
                ensure_ascii=False,
                indent=2,
                default=str,
            )

            story.append(
                Preformatted(
                    escape(formatted),
                    code_style,
                )
            )

        elif heading.lower() in {
            "source code",
            "recommended code",
        }:
            story.append(
                Preformatted(
                    escape(str(content)),
                    code_style,
                )
            )

        else:
            text = str(content).replace("\n", "<br/>")

            story.append(
                Paragraph(
                    escape(text).replace("&lt;br/&gt;", "<br/>"),
                    body_style,
                )
            )

        story.append(Spacer(1, 5))

    document.build(story)

    pdf = buffer.getvalue()
    buffer.close()

    return pdf


def download_pdf(pdf, filename):
    response = HttpResponse(
        pdf,
        content_type="application/pdf",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )

    return response


def safe_filename(value):
    filename = re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        str(value),
    ).strip("_")

    return (filename or "studentcode_report")[:80]


@api_view(["POST"])
def generate_analysis_pdf(request):
    """
    Generate a PDF from Python or Django analysis results.

    Expected input:
    {
        "title": "Python Analysis",
        "data": {
            ... analysis API response ...
        }
    }
    """

    data = request.data.get("data")

    if not isinstance(data, dict):
        return Response(
            {
                "status": "error",
                "message": "A valid analysis data object is required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if data.get("status") != "success":
        return Response(
            {
                "status": "error",
                "message": "Only successful analysis results can be reported.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    title = request.data.get(
        "title",
        "Code Analysis Report",
    )

    if not isinstance(title, str) or not title.strip():
        return Response(
            {
                "status": "error",
                "message": "Report title is required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    sections = [
        ("Analysis Summary", data.get("summary")),
        ("Code Structure", data.get("structure")),
        ("Complexity Analysis", data.get("complexity")),
        ("Detected Findings", data.get("findings", [])),
        (
            "Code Improvement Suggestions",
            data.get(
                "improvement_suggestions",
                data.get("suggestions", []),
            ),
        ),
        ("AI Explanation", data.get("ai_insights")),
        ("Limitations", data.get("limitations", [])),
    ]

    if data.get("code"):
        sections.append(("Source Code", data["code"]))

    pdf = create_pdf(title, sections)

    GeneratedReport.objects.create(
        title=title.strip(),
        report_type="code_analysis",
        content=data,
    )

    filename = safe_filename(title) + ".pdf"

    return download_pdf(pdf, filename)


@api_view(["GET"])
def generate_project_assessment_pdf(request, project_id):
    """
    Generate a PDF from the latest saved project assessment.
    """

    project = get_object_or_404(
        StudentProject,
        id=project_id,
    )

    assessment = (
        ProjectAssessment.objects
        .filter(project=project)
        .order_by("-created_at")
        .first()
    )

    if assessment is None:
        return Response(
            {
                "status": "error",
                "message": "No assessment exists for this project.",
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    sections = [
        ("Project Title", project.title),
        ("Project Description", project.description),
        ("Project Type", project.project_type),
        ("Assessment Type", assessment.assessment_type),
        ("Assessment Status", assessment.status),
        ("Project Structure", assessment.structure_report),
        ("Code Review", assessment.code_review),
        (
            "Code Improvement Suggestions",
            assessment.improvement_suggestions,
        ),
        (
            "Technical Explanation",
            assessment.technical_explanation,
        ),
        ("Project Summary", assessment.project_summary),
    ]

    pdf = create_pdf(
        f"Project Assessment - {project.title}",
        sections,
    )

    GeneratedReport.objects.create(
        title=f"Project Assessment - {project.title}",
        report_type="project_assessment",
        project=project,
        content={
            "structure_report": assessment.structure_report,
            "code_review": assessment.code_review,
            "improvement_suggestions": (
                assessment.improvement_suggestions
            ),
            "technical_explanation": (
                assessment.technical_explanation
            ),
            "project_summary": assessment.project_summary,
        },
    )

    filename = (
        f"project_assessment_{project.id}.pdf"
    )

    return download_pdf(pdf, filename)
