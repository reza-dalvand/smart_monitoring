# dashboard/views.py
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from assignments.models import Assignment, AssignmentSubmission
from attendance.models import AttendanceRequest, AttendanceSubmission
from classrooms.models import Classroom, ClassroomMembership
from examinations.models import Examination


@login_required
def home(request):
    u = request.user
    if u.is_system_admin:
        return redirect("system:teacher_list")
    now = timezone.now()
    ctx = {}
    if u.is_teacher:
        my_classes = Classroom.objects.filter(teacher=u)
        ctx = {
            "classes_count": my_classes.filter(is_active=True).count(),
            "students_count": ClassroomMembership.objects.filter(
                classroom__teacher=u, status="active").count(),
            "active_exams": Examination.objects.filter(
                classroom__teacher=u, is_published=True, starts_at__lte=now, ends_at__gte=now).count(),
            "active_assignments": Assignment.objects.filter(
                classroom__teacher=u, is_active=True, due_at__gte=now).count(),
            "ungraded_submissions": AssignmentSubmission.objects.filter(
                assignment__classroom__teacher=u, grade__isnull=True).count(),
            "pending_attendance": AttendanceSubmission.objects.filter(
                request__classroom__teacher=u, status="finalized", verdict="pending").count(),
        }
    elif u.is_student:
        membership = ClassroomMembership.objects.filter(student=u, status="active") \
            .select_related("classroom__teacher").first()
        suspended = ClassroomMembership.objects.filter(student=u, status="suspended") \
            .select_related("classroom__teacher").first()
        ctx = {"membership": membership, "suspended": suspended,
               "active_requests": AttendanceRequest.objects.filter(
                   classroom=membership.classroom, is_active=True,
                   starts_at__lte=now, ends_at__gte=now) if membership else []}
    return render(request, "dashboard/home.html", ctx)