from django.db import transaction
from django.utils import timezone

from attendance.models import (AttendanceRequest, AttendanceSubmission,
                               AttendanceImage, AttendanceHistory)
from classrooms.services import get_current_membership
from common.validators import validate_image_file


class AttendanceError(Exception):
    pass

class NotClassMemberError(AttendanceError):
    pass

class RequestUnavailableError(AttendanceError):
    pass

class SubmissionLockedError(AttendanceError):
    pass

class EmptySubmissionError(AttendanceError):
    pass


def gate_passed(*, student, activity):
    """گیت §9.2: ثبت نهایی کافی است؛ رأی معلم لازم نیست."""
    if not activity.require_attendance:
        return True
    req = activity.attendance_request
    if req is None:
        return False
    return AttendanceSubmission.objects.filter(
        request=req, student=student, status=AttendanceSubmission.Status.FINALIZED).exists()


# ───────── معلم: درخواست‌ها ─────────

def teacher_requests(teacher):
    return (AttendanceRequest.objects.filter(classroom__teacher=teacher).select_related("classroom")
            .order_by("-starts_at"))


def create_request(*, teacher, classroom, data):
    if classroom.teacher_id != teacher.id:
        raise AttendanceError("دسترسی به این کلاس مجاز نیست.")
    return AttendanceRequest.objects.create(classroom=classroom, created_by=teacher, **data)


def update_request(*, request, data):
    for k, v in data.items():
        setattr(request, k, v)
    request.save()
    return request


def set_request_active(*, request, active):
    request.is_active = active
    request.save(update_fields=["is_active"])


def delete_request(*, request):
    if request.submissions.exists():
        request.is_active = False
        request.save(update_fields=["is_active"])
        return "deactivated"
    request.delete()
    return "deleted"


def _own_submission(actor, submission):
    if submission.request.classroom.teacher_id != actor.id:
        raise AttendanceError("دسترسی مجاز نیست.")


def set_verdict(*, actor, submission, verdict):
    _own_submission(actor, submission)
    old = submission.verdict
    submission.verdict = verdict
    submission.save(update_fields=["verdict", "updated_at"])
    AttendanceHistory.objects.create(submission=submission, actor=actor,
                                     action=AttendanceHistory.Action.VERDICT_SET,
                                     detail={"old": old, "new": verdict})


def reopen_submission(*, actor, submission):
    _own_submission(actor, submission)
    if submission.status != AttendanceSubmission.Status.FINALIZED:
        raise AttendanceError("فقط ارسال نهایی‌شده باز می‌شود.")
    submission.status = AttendanceSubmission.Status.DRAFT
    submission.verdict = AttendanceSubmission.Verdict.PENDING
    submission.finalized_at = None
    submission.revision += 1
    submission.save()
    AttendanceHistory.objects.create(submission=submission, actor=actor,
                                     action=AttendanceHistory.Action.REOPENED,
                                     detail={"revision": submission.revision})


# ───────── دانش‌آموز: ارسال تصویری ─────────

def _check_window(request):
    now = timezone.now()
    if not request.is_active or not (request.starts_at <= now <= request.ends_at):
        raise RequestUnavailableError("درخواست حضور فعال نیست.")


def get_or_create_submission(*, student, request):
    membership = get_current_membership(student)
    if membership is None or membership.classroom_id != request.classroom_id:
        raise NotClassMemberError("شما عضو این کلاس نیستید.")
    submission = AttendanceSubmission.objects.filter(request=request, student=student).first()
    if submission is None:
        _check_window(request)
        submission = AttendanceSubmission.objects.create(request=request, student=student)
    return submission


def _editable(submission):
    if submission.status != AttendanceSubmission.Status.DRAFT:
        raise SubmissionLockedError("پس از ثبت نهایی امکان ویرایش نیست.")


@transaction.atomic
def add_images(*, student, submission, files):
    if submission.student_id != student.id:
        raise AttendanceError("دسترسی مجاز نیست.")
    _editable(submission)
    _check_window(submission.request)
    if not files:
        raise AttendanceError("تصویری انتخاب نشده.")
    for f in files:
        validate_image_file(f)
        AttendanceImage.objects.create(submission=submission, image=f,
                                       original_name=f.name, size=f.size)
        AttendanceHistory.objects.create(submission=submission, actor=student,
                                         action=AttendanceHistory.Action.IMAGE_ADDED,
                                         detail={"name": f.name})
    return submission


@transaction.atomic
def remove_image(*, student, submission, image_id):
    if submission.student_id != student.id:
        raise AttendanceError("دسترسی مجاز نیست.")
    _editable(submission)
    image = AttendanceImage.objects.filter(pk=image_id, submission=submission).first()
    if image is None:
        raise AttendanceError("تصویر یافت نشد.")
    name = image.original_name
    image.image.delete(save=False)
    image.delete()
    AttendanceHistory.objects.create(submission=submission, actor=student,
                                     action=AttendanceHistory.Action.IMAGE_REMOVED,
                                     detail={"name": name})


@transaction.atomic
def finalize(*, student, submission):
    if submission.student_id != student.id:
        raise AttendanceError("دسترسی مجاز نیست.")
    _editable(submission)
    _check_window(submission.request)
    if not submission.images.exists():
        raise EmptySubmissionError("حداقل یک تصویر لازم است.")
    submission.status = AttendanceSubmission.Status.FINALIZED
    submission.finalized_at = timezone.now()
    submission.save()
    AttendanceHistory.objects.create(submission=submission, actor=student,
                                     action=AttendanceHistory.Action.FINALIZED,
                                     detail={"revision": submission.revision})
    from face import services as face_services      # lazy + اختیاری
    face_services.on_finalize(submission)
    return submission