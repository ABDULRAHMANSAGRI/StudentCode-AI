
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .profiler import profile_python_code

from ai_engine.analysis_service import generate_analysis_insights


@api_view(["POST"])
def profile_python_api(request):
    """
    Profile explicitly trusted Python code.

    IMPORTANT:
    trusted_code is an acknowledgement, not a sandbox.
    """

    code = request.data.get("code", "")
    trusted_code = request.data.get("trusted_code", False)
    timeout_seconds = request.data.get("timeout_seconds", 5)

    if not isinstance(code, str) or not code.strip():
        return Response(
            {
                "status": "error",
                "message": "Valid Python code is required.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if trusted_code is not True:
        return Response(
            {
                "status": "error",
                "message": (
                    "Profiling is restricted to trusted code. "
                    "Set trusted_code to true only for code "
                    "you control and trust."
                ),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not 1 <= timeout_seconds <= 10
    ):
        return Response(
            {
                "status": "error",
                "message": (
                    "timeout_seconds must be between 1 and 10."
                ),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    result = profile_python_code(
        source_code=code,
        timeout_seconds=timeout_seconds,
    )

    if result.get("status") != "success":

        if result.get("error") == "Execution timed out.":
            return Response(
                result,
                status=status.HTTP_408_REQUEST_TIMEOUT,
            )

        return Response(
            result,
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Send actual profiling measurements to the local SLM.
    ai_result = generate_analysis_insights(
        analysis_type="Python runtime and memory profiling interpretation",
        evidence=result,
        code=code,
    )

    result["ai_status"] = ai_result["status"]

    if ai_result["status"] == "success":
        result["ai_insights"] = ai_result["explanation"]
    else:
        result["ai_insights"] = None
        result["ai_message"] = ai_result["message"]

    return Response(
        result,
        status=status.HTTP_200_OK,
    )
