
from django.urls import path
from .views import assess_project_api

urlpatterns = [
    path("assess/", assess_project_api, name="assess_project"),
]
