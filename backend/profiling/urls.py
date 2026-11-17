
from django.urls import path

from .views import profile_python_api


urlpatterns = [
    path(
        "python/",
        profile_python_api,
        name="profile_python",
    ),
]
