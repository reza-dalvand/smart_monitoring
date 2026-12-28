# assignments/urls.py
from django.urls import path
from assignments import views

app_name = "assignments"
urlpatterns = [
    path("", views.assignment_list, name="list"),
    path("new/", views.assignment_create, name="create"),
    path("<int:pk>/", views.assignment_detail, name="detail"),
    path("<int:pk>/edit/", views.assignment_edit, name="edit"),
    path("<int:pk>/toggle/", views.assignment_toggle, name="toggle"),
    path("<int:pk>/delete/", views.assignment_delete, name="delete"),
    path("<int:pk>/submission/<int:submission_pk>/", views.submission_grade, name="grade"),
    path("file/<int:pk>/", views.file_download, name="file_download"),
]