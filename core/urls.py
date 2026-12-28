from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

urlpatterns = [
    path("healthz", lambda request: HttpResponse("ok")),   # قرارداد Smoke test حفظ شد
    path("admin/", admin.site.urls),                        # فقط superuser عملیاتی
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("manage/", include("accounts.system_urls", namespace="system")),
    path("", include("dashboard.urls", namespace="dashboard")),
    # فازهای بعد: classrooms/ assignments/ exams/ attendance/
]