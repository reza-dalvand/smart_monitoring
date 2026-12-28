# classrooms/urls.py
from django.urls import path
from classrooms import views

app_name = "classrooms"
urlpatterns = [
    path("", views.class_list, name="list"),
    path("new/", views.class_create, name="create"),
    path("<int:pk>/", views.class_detail, name="detail"),
    path("<int:pk>/edit/", views.class_edit, name="edit"),
    path("<int:pk>/toggle/", views.class_toggle, name="toggle"),
    path("<int:pk>/delete/", views.class_delete, name="delete"),
    path("<int:pk>/students/<int:student_pk>/remove/", views.student_remove, name="remove_student"),
]