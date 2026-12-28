from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles, allow_superuser=True):
    """کنترل دسترسی سمت Backend؛ 403 صریح به‌جای redirect (ضد IDOR و دستکاری نقش)."""
    def decorator(view):
        @wraps(view)
        @login_required
        def _wrapped(request, *args, **kwargs):
            u = request.user
            ok = u.role in roles or (allow_superuser and u.is_superuser)
            if not ok:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return _wrapped
    return decorator


system_required = role_required("system")
teacher_required = role_required("teacher", allow_superuser=False)
student_required = role_required("student", allow_superuser=False)