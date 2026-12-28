# classrooms/onboarding_urls.py
from django.urls import path
from classrooms import views

app_name = "onboarding"
urlpatterns = [
    path("", views.onboarding_teachers, name="teachers"),
    path("teacher/<int:teacher_pk>/", views.onboarding_classes, name="classes"),
    path("join/<int:classroom_pk>/", views.onboarding_join, name="join"),
]