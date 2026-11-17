from django.urls import path
from .views import health_check, chat_api

urlpatterns = [
    path("health/", health_check),
    path("chat/", chat_api),
]