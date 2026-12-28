# assignments/student_urls.py
from django.urls import path
from assignments import views

app_name = "my_assignments"
urlpatterns = [
    path("", views.student_list, name="list"),
    path("<int:pk>/", views.student_detail, name="detail"),
    path("file/<int:pk>/", views.file_download, name="file_download"),
]