from django.shortcuts import redirect

from classrooms import services


class StudentOnboardingMiddleware:
    """دانش‌آموز بدون کلاس به انتخاب معلم/کلاس هدایت می‌شود؛ دانش‌آموز معلق مسدود نمی‌شود.
    صفحات معلم/مدیر از گیت مستثنا هستند تا کنترل نقش، ۴۰۳ صریح بدهد (نه redirect)."""

    ALLOWED_PREFIXES = ("/onboarding/", "/accounts/", "/static/", "/healthz", "/admin/",
                        "/classrooms/", "/manage/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (user and user.is_authenticated and user.is_student
                and not any(request.path.startswith(p) for p in self.ALLOWED_PREFIXES)
                and services.onboarding_state(user) == "free"):
            return redirect("onboarding:teachers")
        return self.get_response(request)