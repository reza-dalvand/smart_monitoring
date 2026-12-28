from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from classrooms.models import Classroom, ClassroomMembership

User = get_user_model()


class ClassroomError(Exception):
    """خطای دامنه کلاس/عضویت."""


class AlreadyMemberError(ClassroomError):
    pass


class ClassroomUnavailableError(ClassroomError):
    pass


class NotClassOwnerError(ClassroomError):
    pass


def active_teachers():
    return (User.objects.filter(role=User.Role.TEACHER, is_active=True,
                                teacher_profile__deleted_at__isnull=True)
            .annotate(active_classes=Count("classrooms", filter=Q(classrooms__is_active=True)))
            .order_by("first_name", "last_name", "username"))


def teacher_classes(teacher):
    return (Classroom.objects.filter(teacher=teacher)
            .annotate(students_count=Count("memberships",
                      filter=Q(memberships__status=ClassroomMembership.Status.ACTIVE)))
            .order_by("-created_at"))


def create_classroom(*, teacher, name, description=""):
    return Classroom.objects.create(teacher=teacher, name=name.strip(), description=description)


def update_classroom(*, classroom, name, description):
    classroom.name = name.strip()
    classroom.description = description
    classroom.save(update_fields=["name", "description"])
    return classroom


def set_classroom_active(*, classroom, active):
    classroom.is_active = active
    classroom.save(update_fields=["is_active"])


def classroom_has_records(classroom):
    return (classroom.memberships.exists() or classroom.assignments.exists()
            or classroom.examinations.exists() or classroom.attendance_requests.exists())


def delete_classroom(*, classroom):
    """بدون سابقه → حذف سخت؛ دارای سابقه → غیرفعال‌سازی (حفظ سوابق)."""
    if classroom_has_records(classroom):
        classroom.is_active = False
        classroom.save(update_fields=["is_active"])
        return "deactivated"
    classroom.delete()
    return "deleted"


def get_current_membership(student):
    return (ClassroomMembership.objects
            .filter(student=student, status=ClassroomMembership.Status.ACTIVE)
            .select_related("classroom__teacher").first())


def get_suspended_membership(student):
    return (ClassroomMembership.objects
            .filter(student=student, status=ClassroomMembership.Status.SUSPENDED)
            .select_related("classroom__teacher").first())


def onboarding_state(student):
    if get_current_membership(student):
        return "member"
    if get_suspended_membership(student):
        return "suspended"
    return "free"


@transaction.atomic
def join_classroom(*, student, classroom):
    if not student.is_student:
        raise ClassroomError("فقط دانش‌آموز می‌تواند عضو کلاس شود.")
    profile = getattr(classroom.teacher, "teacher_profile", None)
    if not classroom.is_active or not classroom.teacher.is_active or (profile and profile.deleted_at):
        raise ClassroomUnavailableError("این کلاس فعال نیست.")
    if onboarding_state(student) != "free":
        raise AlreadyMemberError("شما هم‌اکنون عضو یک کلاس هستید.")
    try:
        return ClassroomMembership.objects.create(
            classroom=classroom, student=student, status=ClassroomMembership.Status.ACTIVE)
    except IntegrityError:
        raise AlreadyMemberError("شما هم‌اکنون عضو یک کلاس هستید.")


@transaction.atomic
def remove_student(*, actor, classroom, student):
    if classroom.teacher_id != actor.id:
        raise NotClassOwnerError("دسترسی به این کلاس مجاز نیست.")
    m = ClassroomMembership.objects.filter(
        classroom=classroom, student=student, status=ClassroomMembership.Status.ACTIVE).first()
    if m is None:
        raise ClassroomError("این دانش‌آموز عضو فعال این کلاس نیست.")
    m.status = ClassroomMembership.Status.REMOVED
    m.removed_at = timezone.now()
    m.removed_by = actor
    m.save(update_fields=["status", "removed_at", "removed_by"])
    return m