from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from assignments import services
from assignments.forms import AssignmentForm, GradeForm, SubmissionForm
from assignments.models import Assignment, AssignmentFile, AssignmentSubmission
from attendance.services import gate_passed
from classrooms.models import ClassroomMembership
from classrooms.services import get_current_membership
from common.access import student_required, teacher_required
from common.files import protected_file_response
from grading import services as grading_services
from grading.models import GradingHistory


def _my_assignment(user, pk):
    return get_object_or_404(Assignment, pk=pk, classroom__teacher=user)


# ───────── معلم ─────────

@teacher_required
def assignment_list(request):
    qs = services.teacher_assignments(request.user)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "assignments/list.html", {"page": page, "q": q})


@teacher_required
def assignment_create(request):
    form = AssignmentForm(request.POST or None, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        classroom = data.pop("classroom")
        services.create_assignment(teacher=request.user, classroom=classroom, data=data)
        messages.success(request, "تکلیف ایجاد شد.")
        return redirect("assignments:list")
    return render(request, "assignments/form.html", {"form": form, "title": "ایجاد تکلیف"})


@teacher_required
def assignment_edit(request, pk):
    assignment = _my_assignment(request.user, pk)
    form = AssignmentForm(request.POST or None, instance=assignment, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        data.pop("classroom", None)
        services.update_assignment(assignment=assignment, data=data)
        messages.success(request, "تکلیف به‌روزرسانی شد.")
        return redirect("assignments:detail", pk=assignment.pk)
    return render(request, "assignments/form.html",
                  {"form": form, "title": "ویرایش تکلیف", "assignment": assignment})


@teacher_required
def assignment_detail(request, pk):
    assignment = _my_assignment(request.user, pk)
    members = (ClassroomMembership.objects.filter(classroom=assignment.classroom, status="active")
               .select_related("student").order_by("student__first_name", "student__last_name"))
    subs = {s.student_id: s for s in assignment.submissions.select_related("grade").all()}
    roster = [{"student": m.student, "submission": subs.get(m.student_id)} for m in members]
    return render(request, "assignments/detail.html", {"assignment": assignment, "roster": roster})


@teacher_required
@require_POST
def assignment_toggle(request, pk):
    assignment = _my_assignment(request.user, pk)
    services.set_assignment_active(assignment=assignment, active=not assignment.is_active)
    messages.success(request, "وضعیت تکلیف تغییر کرد.")
    return redirect("assignments:list")


@teacher_required
def assignment_delete(request, pk):
    assignment = _my_assignment(request.user, pk)
    has_submissions = assignment.submissions.exists()
    if request.method == "POST":
        result = services.delete_assignment(assignment=assignment)
        messages.success(request, "تکلیف حذف شد." if result == "deleted"
                         else "تکلیف دارای پاسخ است؛ به‌جای حذف، غیرفعال شد.")
        return redirect("assignments:list")
    return render(request, "assignments/confirm_delete.html",
                  {"assignment": assignment, "has_submissions": has_submissions})


@teacher_required
def submission_grade(request, pk, submission_pk):
    assignment = _my_assignment(request.user, pk)
    submission = get_object_or_404(
        AssignmentSubmission.objects.select_related("student", "assignment"),
        pk=submission_pk, assignment=assignment)
    grade = getattr(submission, "grade", None)
    form = GradeForm(request.POST or None,
                     initial={"score": grade.score if grade else None,
                              "feedback": grade.feedback if grade else ""})
    if request.method == "POST" and form.is_valid():
        try:
            grading_services.record_grade(
                actor=request.user, submission=submission,
                score=form.cleaned_data["score"], feedback=form.cleaned_data["feedback"])
            messages.success(request, "نمره و بازخورد ثبت شد.")
            return redirect("assignments:detail", pk=assignment.pk)
        except grading_services.GradingError as e:
            messages.error(request, str(e))
    history = GradingHistory.objects.filter(
        content_type=ContentType.objects.get_for_model(submission), object_id=submission.pk)
    return render(request, "assignments/grade.html",
                  {"assignment": assignment, "submission": submission, "form": form, "history": history})


# ───────── دانلود خصوصی (مشترک معلم/دانش‌آموز) ─────────

@login_required
def file_download(request, pk):
    f = get_object_or_404(
        AssignmentFile.objects.select_related("submission__assignment__classroom", "submission__student"),
        pk=pk)
    s = f.submission
    u = request.user
    if not (s.student_id == u.id or s.assignment.classroom.teacher_id == u.id):
        raise PermissionDenied
    return protected_file_response(f.file, f.original_name)


# ───────── دانش‌آموز ─────────

@student_required
def student_list(request):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    now = timezone.now()
    qs = (Assignment.objects.filter(classroom=membership.classroom, is_active=True, published_at__lte=now)
          .order_by("-published_at"))
    subs = {s.assignment_id: s for s in
            AssignmentSubmission.objects.filter(student=request.user, assignment__in=qs).select_related("grade")}
    items = [{"assignment": a, "submission": subs.get(a.id)} for a in qs]
    return render(request, "assignments/student_list.html", {"items": items, "membership": membership})


@student_required
def student_detail(request, pk):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    assignment = get_object_or_404(Assignment, pk=pk, classroom=membership.classroom,
                                   is_active=True, published_at__lte=timezone.now())
    submission = (AssignmentSubmission.objects.filter(assignment=assignment, student=request.user)
                  .select_related("grade").first())
    gate_ok = gate_passed(student=request.user, activity=assignment)
    can_submit = gate_ok and timezone.now() <= assignment.due_at and (submission is None or assignment.allow_resubmission)
    form = SubmissionForm(initial={"text": submission.text if submission else ""})
    if request.method == "POST":
        if not can_submit:
            messages.error(request, "امکان ارسال وجود ندارد.")
            return redirect("my_assignments:detail", pk=assignment.pk)
        try:
            services.submit_assignment(
                student=request.user, assignment=assignment,
                text=request.POST.get("text", ""), files=request.FILES.getlist("files"))
            messages.success(request, "پاسخ شما ثبت شد.")
        except services.AssignmentError as e:
            messages.error(request, str(e))
        return redirect("my_assignments:detail", pk=assignment.pk)
    return render(request, "assignments/student_detail.html",
                  {"assignment": assignment, "submission": submission, "form": form,
                   "gate_ok": gate_ok, "can_submit": can_submit})