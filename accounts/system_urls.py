# accounts/system_urls.py
from django.urls import path

from accounts import views

app_name = "system"
urlpatterns = [
    path("teachers/", views.teacher_list, name="teacher_list"),
    path("teachers/new/", views.teacher_create, name="teacher_create"),
    path("teachers/<int:pk>/edit/", views.teacher_edit, name="teacher_edit"),
    path("teachers/<int:pk>/toggle/", views.teacher_toggle, name="teacher_toggle"),
    path("teachers/<int:pk>/delete/", views.teacher_delete, name="teacher_delete"),
    path("teachers/<int:pk>/password/", views.teacher_password, name="teacher_password"),
    path("teachers/<int:pk>/release/", views.teacher_release, name="teacher_release"),
]