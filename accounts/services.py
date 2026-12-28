from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from accounts.models import LoginAttempt, StudentProfile, TeacherProfile
from classrooms.models import Classroom, ClassroomMembership

User = get_user_model()


@transaction.atomic
def register_student(*, username, password, first_name, last_name):
    """ثبت‌نام عمومی فقط و فقط دانش‌آموز می‌سازد — نقش از ورودی HTTP گرفته نمی‌شود."""
    user = User.objects.create_user(username=username, password=password,
                                    first_name=first_name, last_name=last_name,
                                    role=User.Role.STUDENT)
    StudentProfile.objects.create(user=user)
    return user


@transaction.atomic
def create_teacher(*, username, password, first_name, last_name):
    user = User.objects.create_user(username=username, password=password,
                                    first_name=first_name, last_name=last_name,
                                    role=User.Role.TEACHER, is_staff=False, is_superuser=False)
    TeacherProfile.objects.create(user=user, must_change_password=True)
    return user


def reset_teacher_password(*, teacher, new_password):
    teacher.set_password(new_password)                # هش استاندارد Django
    teacher.save(update_fields=["password"])
    teacher.teacher_profile.must_change_password = True
    teacher.teacher_profile.save(update_fields=["must_change_password"])


def set_teacher_active(*, teacher, active: bool):
    teacher.is_active = active
    teacher.save(update_fields=["is_active"])


@transaction.atomic
def soft_delete_teacher(*, teacher):
    """حذف نرم: ورود مسدود، کلاس‌ها غیرفعال، عضویت‌ها معلق — همه سوابق حفظ می‌شوند."""
    teacher.is_active = False
    teacher.save(update_fields=["is_active"])
    profile = teacher.teacher_profile
    profile.deleted_at = timezone.now()
    profile.save(update_fields=["deleted_at"])
    Classroom.objects.filter(teacher=teacher).update(is_active=False)
    ClassroomMembership.objects.filter(
        classroom__teacher=teacher, status=ClassroomMembership.Status.ACTIVE,
    ).update(status=ClassroomMembership.Status.SUSPENDED)


@transaction.atomic
def release_students(*, actor, teacher):
    """تعیین تکلیف کنترل‌شده عضویت‌های معلق پس از حذف معلم → دانش‌آموز آزاد می‌شود."""
    return ClassroomMembership.objects.filter(
        classroom__teacher=teacher, status=ClassroomMembership.Status.SUSPENDED,
    ).update(status=ClassroomMembership.Status.REMOVED,
             removed_at=timezone.now(), removed_by=actor,
             note="آزادسازی پس از غیرفعال‌شدن معلم")


# ── محدودسازی تلاش ورود (DB-backed؛ بین Gunicorn workerها مشترک) ──

def client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (xff.split(",")[0].strip() or request.META.get("REMOTE_ADDR")) if xff \
        else request.META.get("REMOTE_ADDR")


def login_is_locked(username, ip):
    cfg = settings.LOGIN_THROTTLE
    now = timezone.now()
    window_start = now - timezone.timedelta(seconds=cfg["WINDOW_SECONDS"])
    qs = LoginAttempt.objects.filter(username=username, ip=ip, created_at__gte=window_start)
    last_ok = qs.filter(successful=True).order_by("-created_at").values_list("created_at", flat=True).first()
    if last_ok:
        qs = qs.filter(created_at__gt=last_ok)
    return qs.filter(successful=False).count() >= cfg["MAX_FAILURES"]


def record_login_attempt(username, ip, successful):
    LoginAttempt.objects.create(username=username, ip=ip, successful=successful)
    LoginAttempt.objects.filter(
        username=username,
        created_at__lt=timezone.now() - timezone.timedelta(days=1),
    ).delete()