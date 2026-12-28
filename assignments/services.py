from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from assignments.models import Assignment, AssignmentFile, AssignmentSubmission
from attendance.services import gate_passed
from classrooms.services import get_current_membership
from common.validators import validate_document
from grading import services as grading_services


class AssignmentError(Exception):
    pass


class AssignmentUnavailableError(AssignmentError):
    pass


class NotClassMemberError(AssignmentError):
    pass


class DeadlinePassedError(AssignmentError):
    pass


class AttendanceRequiredError(AssignmentError):
    pass


class ResubmissionNotAllowedError(AssignmentError):
    pass


class SubmissionContentError(AssignmentError):
    pass


def teacher_assignments(teacher):
    return (Assignment.objects.filter(classroom__teacher=teacher).select_related("classroom")
            .annotate(submissions_count=Count("submissions", distinct=True),
                      graded_count=Count("submissions__grade", distinct=True))
            .order_by("-published_at"))


def create_assignment(*, teacher, classroom, data):
    if classroom.teacher_id != teacher.id:
        raise AssignmentError("دسترسی به این کلاس مجاز نیست.")
    return Assignment.objects.create(classroom=classroom, created_by=teacher, **data)


def update_assignment(*, assignment, data):
    for key, value in data.items():
        setattr(assignment, key, value)
    assignment.save()
    return assignment


def set_assignment_active(*, assignment, active):
    assignment.is_active = active
    assignment.save(update_fields=["is_active"])


def delete_assignment(*, assignment):
    if assignment.submissions.exists():
        assignment.is_active = False
        assignment.save(update_fields=["is_active"])
        return "deactivated"
    assignment.delete()
    return "deleted"


@transaction.atomic
def submit_assignment(*, student, assignment, text="", files=None):
    files = files or []
    membership = get_current_membership(student)
    if membership is None or membership.classroom_id != assignment.classroom_id:
        raise NotClassMemberError("شما عضو این کلاس نیستید.")
    now = timezone.now()
    if not assignment.is_active or assignment.published_at > now:
        raise AssignmentUnavailableError("این تکلیف در دسترس نیست.")
    if now > assignment.due_at:
        raise DeadlinePassedError("مهلت ارسال این تکلیف پایان یافته است.")
    if not gate_passed(student=student, activity=assignment):
        raise AttendanceRequiredError("ابتدا باید حضور و غیاب را ثبت نهایی کنید.")
    text = (text or "").strip()
    if text and not assignment.allow_text:
        raise SubmissionContentError("ارسال توضیحات متنی برای این تکلیف مجاز نیست.")
    if files and not assignment.allow_files:
        raise SubmissionContentError("ارسال فایل برای این تکلیف مجاز نیست.")
    if not text and not files:
        raise SubmissionContentError("پاسخ نمی‌تواند خالی باشد.")
    for f in files:
        validate_document(f)

    submission = AssignmentSubmission.objects.filter(assignment=assignment, student=student).first()
    if submission is None:
        submission = AssignmentSubmission.objects.create(
            assignment=assignment, student=student, text=text, last_submitted_at=now)
    else:
        if not assignment.allow_resubmission:
            raise ResubmissionNotAllowedError("ارسال مجدد برای این تکلیف مجاز نیست.")
        grading_services.clear_grade(actor=student, submission=submission, reason="resubmission")
        submission.text = text
        submission.last_submitted_at = now
        submission.submit_count += 1
        submission.save(update_fields=["text", "last_submitted_at", "submit_count"])
        for old in list(submission.files.all()):
            old.file.delete(save=False)
            old.delete()
    for f in files:
        AssignmentFile.objects.create(
            submission=submission, file=f, original_name=f.name, size=f.size,
            content_type=getattr(f, "content_type", "") or "")
    return submission