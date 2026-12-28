# examinations/student_urls.py
from django.urls import path
from examinations import views

app_name = "my_exams"
urlpatterns = [
    path("", views.student_exam_list, name="list"),
    path("<int:pk>/", views.student_exam_detail, name="detail"),
    path("<int:pk>/start/", views.attempt_start, name="start"),
    path("attempt/<int:attempt_id>/", views.player, name="player"),
    path("attempt/<int:attempt_id>/result/", views.result, name="result"),
]