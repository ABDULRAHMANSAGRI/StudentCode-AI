
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from ai_engine.inference import generate_answer


@api_view(["GET"])
def health_check(request):
    return Response({
        "status": "success",
        "message": "Performance Platform Backend is running",
        "services": {
            "backend": "online",
            "database": "configured",
            "ai_model": "not_loaded_yet"
        }
    })


@api_view(["POST"])
def chat_api(request):
    message = request.data.get("message", "").strip()
    code = request.data.get("code", "")

    if not isinstance(message, str) or not message:
        return Response(
            {"error": "A valid message is required."},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not isinstance(code, str):
        return Response(
            {"error": "Code must be a string."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        answer = generate_answer(message, code)

        return Response({
            "status": "success",
            "answer": answer
        })

    except Exception as error:
        print(f"AI inference error: {error}")

        return Response(
            {
                "status": "error",
                "message": "The AI model could not generate a response.",
                "detail": str(error)
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE
        )
