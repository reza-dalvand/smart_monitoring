from attendance.models import AttendanceSubmission


def gate_passed(*, student, activity):
    """شرط حضور قبل از فعالیت: ارسال نهایی کافی است، تأیید معلم لازم نیست (فاز ۶)."""
    if not activity.require_attendance:
        return True
    req = activity.attendance_request
    if req is None:
        return False
    return AttendanceSubmission.objects.filter(
        request=req, student=student,
        status=AttendanceSubmission.Status.FINALIZED).exists()