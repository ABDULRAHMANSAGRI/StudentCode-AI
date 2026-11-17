
from django.urls import path

from .views import (
    analyze_python_api,
    analyze_django_api,
    analyze_django_structure_api,
)


urlpatterns = [
    path(
        "python/",
        analyze_python_api,
        name="analyze_python",
    ),
    path(
        "django/",
        analyze_django_api,
        name="analyze_django",
    ),
    path(
        "django/structure/",
        analyze_django_structure_api,
        name="analyze_django_structure",
    ),
]
