# examinations/api_urls.py
from django.urls import path
from examinations import views

app_name = "exam_api"
urlpatterns = [
    path("attempt/<int:attempt_id>/question/<int:qid>/option/<int:n>/", views.api_option, name="option"),
    path("attempt/<int:attempt_id>/question/<int:qid>/save/", views.api_save, name="save"),
    path("attempt/<int:attempt_id>/submit/", views.api_submit, name="submit"),
    path("question/<int:qid>/image/", views.question_image, name="question_image"),
]