from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

urlpatterns = [
    path("healthz", lambda request: HttpResponse("ok")),   # قرارداد Smoke test حفظ شد
    path("admin/", admin.site.urls),                        # فقط superuser عملیاتی
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("manage/", include("accounts.system_urls", namespace="system")),
    path("classrooms/", include("classrooms.urls", namespace="classrooms")),
    path("onboarding/", include("classrooms.onboarding_urls", namespace="onboarding")),
    path("assignments/", include("assignments.urls", namespace="assignments")),
    path("my/assignments/", include("assignments.student_urls", namespace="my_assignments")),
    path("exams/", include("examinations.urls", namespace="exams")),
    path("my/exams/", include("examinations.student_urls", namespace="my_exams")),
    path("api/exams/", include("examinations.api_urls", namespace="exam_api")),
    path("attendance/", include("attendance.urls", namespace="attendance")),
    path("my/attendance/", include("attendance.student_urls", namespace="my_attendance")),
    path("face/", include("face.urls", namespace="face")),
    path("", include("dashboard.urls", namespace="dashboard")),
]