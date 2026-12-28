# examinations/urls.py
from django.urls import path
from examinations import views

app_name = "exams"
urlpatterns = [
    path("", views.exam_list, name="list"),
    path("new/", views.exam_create, name="create"),
    path("<int:pk>/", views.exam_detail, name="detail"),
    path("<int:pk>/edit/", views.exam_edit, name="edit"),
    path("<int:pk>/publish/", views.exam_publish, name="publish"),
    path("<int:pk>/delete/", views.exam_delete, name="delete"),
    path("<int:pk>/questions/new/", views.question_create, name="question_create"),
    path("<int:pk>/questions/<int:qid>/edit/", views.question_edit, name="question_edit"),
    path("<int:pk>/questions/<int:qid>/delete/", views.question_delete, name="question_delete"),
    path("<int:pk>/report/", views.exam_report, name="report"),
    path("<int:pk>/attempt/<int:attempt_id>/", views.attempt_review, name="attempt_review"),
    path("<int:pk>/answer/<int:answer_id>/grade/", views.answer_grade, name="answer_grade"),
    path("<int:pk>/answer/<int:answer_id>/ai-retry/", views.answer_ai_retry, name="answer_ai_retry"),
]