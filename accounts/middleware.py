from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """معلم با رمز اولیه تا تغییر رمز به هیچ صفحه‌ای دسترسی ندارد (جز تغییر رمز/خروج)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (user and user.is_authenticated and user.is_teacher
                and hasattr(user, "teacher_profile")
                and user.teacher_profile.must_change_password):
            allowed = (reverse("accounts:password_change"), reverse("accounts:logout"))
            path = request.path
            if path not in allowed and not path.startswith(settings.STATIC_URL) and path != "/healthz":
                return redirect("accounts:password_change")
        return self.get_response(request)