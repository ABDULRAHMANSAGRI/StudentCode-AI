
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .python_analyzer import analyze_python_code

from .django_analyzer import (
    analyze_django_code,
    analyze_django_project_structure,
)

from ai_engine.analysis_service import generate_analysis_insights


def attach_ai_insights(result, analysis_type, code=""):
    """
    Add SLM interpretation without losing static results.
    """

    ai_result = generate_analysis_insights(
        analysis_type=analysis_type,
        evidence=result,
        code=code,
    )

    result["ai_status"] = ai_result["status"]

    if ai_result["status"] == "success":
        result["ai_insights"] = ai_result["explanation"]
    else:
        result["ai_insights"] = None
        result["ai_message"] = ai_result["message"]

    return result


@api_view(["POST"])
def analyze_python_api(request):

    code = request.data.get("code", "")

    if not isinstance(code, str) or not code.strip():
        return Response(
            {
                "status": "error",
                "message": "Valid Python code is required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = analyze_python_code(code)

        if result["status"] == "error":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = attach_ai_insights(
            result,
            "Python static code analysis and performance optimization",
            code,
        )

        return Response(result, status=status.HTTP_200_OK)

    except Exception:
        return Response(
            {
                "status": "error",
                "message": "Python analysis failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
def analyze_django_api(request):

    code = request.data.get("code", "")

    if not isinstance(code, str) or not code.strip():
        return Response(
            {
                "status": "error",
                "message": "Valid Django Python code is required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = analyze_django_code(code)

        if result["status"] == "error":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = attach_ai_insights(
            result,
            "Django ORM and database performance analysis",
            code,
        )

        return Response(result, status=status.HTTP_200_OK)

    except Exception:
        return Response(
            {
                "status": "error",
                "message": "Django analysis failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
def analyze_django_structure_api(request):

    file_paths = request.data.get("file_paths", [])

    try:
        result = analyze_django_project_structure(file_paths)

        if result["status"] == "error":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        result = attach_ai_insights(
            result,
            "Django project structure assessment",
        )

        return Response(result, status=status.HTTP_200_OK)

    except Exception:
        return Response(
            {
                "status": "error",
                "message": "Django structure analysis failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
