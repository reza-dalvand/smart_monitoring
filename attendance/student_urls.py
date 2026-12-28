# attendance/student_urls.py
from django.urls import path
from attendance import views

app_name = "my_attendance"
urlpatterns = [
    path("", views.student_list, name="list"),
    path("request/<int:pk>/", views.student_detail, name="detail"),
    path("submission/<int:pk>/add/", views.student_add, name="add"),
    path("submission/<int:pk>/remove/<int:image_id>/", views.student_remove, name="remove"),
    path("submission/<int:pk>/finalize/", views.student_finalize, name="finalize"),
    path("image/<int:pk>/", views.image_view, name="image"),
]