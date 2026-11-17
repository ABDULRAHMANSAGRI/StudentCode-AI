
from pathlib import PurePosixPath
import ast

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .models import StudentProject, ProjectAssessment
from .ai_assessment import generate_project_assessment


ALLOWED_EXTENSIONS = {
    ".py", ".html", ".css", ".js",
    ".json", ".txt", ".md",
}

MAX_FILES = 100
MAX_FILE_SIZE = 100_000


def validate_project_files(files):
    if not isinstance(files, list) or not files:
        return None, "Provide a non-empty list of project files."

    if len(files) > MAX_FILES:
        return None, "Maximum 100 files are allowed."

    validated = []

    for item in files:
        if not isinstance(item, dict):
            return None, "Each file must be an object."

        path = item.get("path")
        content = item.get("content")

        if not isinstance(path, str) or not isinstance(content, str):
            return None, "Each file needs a path and text content."

        normalized = path.replace("\\", "/")
        parsed = PurePosixPath(normalized)

        if (
            parsed.is_absolute()
            or ".." in parsed.parts
            or not parsed.parts
        ):
            return None, f"Invalid file path: {path}"

        if parsed.suffix.lower() not in ALLOWED_EXTENSIONS:
            return None, f"Unsupported file type: {path}"

        if len(content.encode("utf-8")) > MAX_FILE_SIZE:
            return None, f"File too large: {path}"

        validated.append({
            "path": str(parsed),
            "content": content,
        })

    return validated, None


def assess_structure(files):
    paths = [item["path"] for item in files]

    python_files = [
        path for path in paths
        if path.endswith(".py")
    ]

    directories = {
        str(PurePosixPath(path).parent)
        for path in paths
        if "/" in path
    }

    return {
        "total_files": len(paths),
        "python_files": len(python_files),
        "directories": sorted(directories),
        "has_manage_py": "manage.py" in paths,
        "has_requirements": "requirements.txt" in paths,
        "has_readme": any(
            PurePosixPath(path).name.lower() == "readme.md"
            for path in paths
        ),
        "file_paths": paths,
    }


def review_python_files(files):
    reviews = []

    for item in files:
        if not item["path"].endswith(".py"):
            continue

        try:
            tree = ast.parse(item["content"])

            functions = [
                node.name
                for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]

            classes = [
                node.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ClassDef)
            ]

            reviews.append({
                "file": item["path"],
                "status": "success",
                "functions": functions,
                "classes": classes,
                "function_count": len(functions),
                "class_count": len(classes),
            })

        except SyntaxError as error:
            reviews.append({
                "file": item["path"],
                "status": "error",
                "message": error.msg,
                "line": error.lineno,
            })

    return reviews


@api_view(["POST"])
def assess_project_api(request):

    # 1. Read request information
    title = request.data.get("title", "Student Project")
    description = request.data.get("description", "")
    project_type = request.data.get("project_type", "python")

    if not isinstance(title, str) or not title.strip():
        return Response(
            {"status": "error", "message": "Project title is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if project_type not in {"python", "django"}:
        return Response(
            {"status": "error", "message": "Invalid project type."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 2. Validate submitted files
    files, error = validate_project_files(
        request.data.get("files")
    )

    if error:
        return Response(
            {"status": "error", "message": error},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 3. Perform static project assessment
    structure = assess_structure(files)
    code_review = review_python_files(files)

    # 4. Generate basic suggestions
    suggestions = []

    if not structure["has_readme"]:
        suggestions.append("Consider adding a README.md file.")

    if not structure["has_requirements"]:
        suggestions.append("Consider adding requirements.txt.")

    syntax_errors = [
        review for review in code_review
        if review["status"] == "error"
    ]

    for review in syntax_errors:
        suggestions.append(
            f"Fix the syntax error in {review['file']} "
            f"at line {review['line']}."
        )

    # 5. Ask the local SLM to assess the evidence
    try:
        ai_result = generate_project_assessment(
            structure,
            code_review,
            files,
        )
    except Exception as error:
        ai_result = {
            "status": "error",
            "message": str(error),
        }

    if ai_result["status"] == "success":
        suggestions.extend(
            ai_result["improvement_suggestions"]
        )

    # 6. Create project record
    project = StudentProject.objects.create(
        title=title.strip(),
        description=(
            description if isinstance(description, str) else ""
        ),
        project_type=project_type,
    )

    # 7. Prepare summary and explanation
    if ai_result["status"] == "success":
        project_summary = ai_result["project_summary"]
        technical_explanation = ai_result["technical_explanation"]
    else:
        project_summary = (
            f"{title}: {structure['total_files']} files, "
            f"{structure['python_files']} Python files."
        )

        technical_explanation = (
            "Static analysis was completed, but AI assessment "
            "could not be completed."
        )

    # 8. Save assessment in database
    assessment = ProjectAssessment.objects.create(
        project=project,
        assessment_type="initial_review",
        status="completed",
        structure_report=structure,
        code_review={"files": code_review},
        improvement_suggestions=suggestions,
        technical_explanation=technical_explanation,
        project_summary=project_summary,
    )

    # 9. Return complete assessment
    return Response({
        "status": "success",
        "project_id": project.id,
        "assessment_id": assessment.id,
        "structure": structure,
        "code_review": code_review,
        "improvement_suggestions": suggestions,
        "technical_explanation": technical_explanation,
        "project_summary": project_summary,
        "code_quality_observations": (
            ai_result.get("code_quality_observations", [])
            if ai_result["status"] == "success"
            else []
        ),
        "ai_status": ai_result["status"],
    }, status=status.HTTP_200_OK)
