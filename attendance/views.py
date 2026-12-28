from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from attendance import services
from attendance.forms import AttendanceRequestForm, VerdictForm
from attendance.models import AttendanceRequest, AttendanceSubmission, AttendanceImage, AttendanceHistory
from classrooms.models import ClassroomMembership
from classrooms.services import get_current_membership
from common.access import student_required, teacher_required


def _my_request(user, pk):
    return get_object_or_404(AttendanceRequest, pk=pk, classroom__teacher=user)


# ───────── معلم ─────────

@teacher_required
def request_list(request):
    qs = services.teacher_requests(request.user)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "attendance/list.html", {"page": page})


@teacher_required
def request_create(request):
    form = AttendanceRequestForm(request.POST or None, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data); classroom = data.pop("classroom")
        services.create_request(teacher=request.user, classroom=classroom, data=data)
        messages.success(request, "درخواست حضور ایجاد شد.")
        return redirect("attendance:list")
    return render(request, "attendance/form.html", {"form": form, "title": "ایجاد درخواست حضور"})


@teacher_required
def request_edit(request, pk):
    req = _my_request(request.user, pk)
    form = AttendanceRequestForm(request.POST or None, instance=req, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data); data.pop("classroom", None)
        services.update_request(request=req, data=data)
        messages.success(request, "درخواست به‌روزرسانی شد.")
        return redirect("attendance:detail", pk=req.pk)
    return render(request, "attendance/form.html", {"form": form, "title": "ویرایش درخواست", "req": req})


@teacher_required
def request_detail(request, pk):
    req = _my_request(request.user, pk)
    members = (ClassroomMembership.objects.filter(classroom=req.classroom, status="active")
               .select_related("student").order_by("student__first_name", "student__last_name"))
    subs = {s.student_id: s for s in req.submissions.all()}
    roster = [{"student": m.student, "submission": subs.get(m.student_id)} for m in members]
    return render(request, "attendance/detail.html", {"req": req, "roster": roster})


@teacher_required
@require_POST
def request_toggle(request, pk):
    req = _my_request(request.user, pk)
    services.set_request_active(request=req, active=not req.is_active)
    messages.success(request, "وضعیت درخواست تغییر کرد.")
    return redirect("attendance:list")


@teacher_required
def request_delete(request, pk):
    req = _my_request(request.user, pk)
    has_subs = req.submissions.exists()
    if request.method == "POST":
        result = services.delete_request(request=req)
        messages.success(request, "درخواست حذف شد." if result == "deleted"
                         else "درخواست دارای ارسال است؛ غیرفعال شد.")
        return redirect("attendance:list")
    return render(request, "attendance/confirm_delete.html", {"req": req, "has_subs": has_subs})


@teacher_required
def submission_review(request, pk, sub_id):
    req = _my_request(request.user, pk)
    submission = get_object_or_404(AttendanceSubmission.objects.select_related("student"),
                                   pk=sub_id, request=req)
    form = VerdictForm(request.POST or None, initial={"verdict": submission.verdict})
    if request.method == "POST" and form.is_valid():
        services.set_verdict(actor=request.user, submission=submission,
                             verdict=form.cleaned_data["verdict"])
        messages.success(request, "وضعیت حضور ثبت شد.")
        return redirect("attendance:detail", pk=req.pk)
    face_check = getattr(submission, "face_check", None)
    history = submission.history.all()
    return render(request, "attendance/review.html",
                  {"req": req, "submission": submission, "form": form,
                   "face_check": face_check, "history": history})


@teacher_required
@require_POST
def submission_reopen(request, pk, sub_id):
    req = _my_request(request.user, pk)
    submission = get_object_or_404(AttendanceSubmission, pk=sub_id, request=req)
    try:
        services.reopen_submission(actor=request.user, submission=submission)
        messages.success(request, "ارسال دانش‌آموز باز شد؛ می‌تواند دوباره ویرایش و ثبت کند.")
    except services.AttendanceError as e:
        messages.error(request, str(e))
    return redirect("attendance:detail", pk=req.pk)


# ───────── تصویر خصوصی (مشترک) ─────────

@login_required
def image_view(request, pk):
    image = get_object_or_404(
        AttendanceImage.objects.select_related("submission__request__classroom", "submission__student"), pk=pk)
    sub = image.submission
    u = request.user
    if not (sub.student_id == u.id or sub.request.classroom.teacher_id == u.id):
        raise PermissionDenied
    resp = FileResponse(image.image.open("rb"))
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ───────── دانش‌آموز ─────────

@student_required
def student_list(request):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    reqs = AttendanceRequest.objects.filter(classroom=membership.classroom, is_active=True).order_by("-starts_at")
    subs = {s.request_id: s for s in AttendanceSubmission.objects.filter(student=request.user, request__in=reqs)}
    items = [{"req": r, "submission": subs.get(r.id)} for r in reqs]
    return render(request, "attendance/student_list.html", {"items": items, "membership": membership})


@student_required
def student_detail(request, pk):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    req = get_object_or_404(AttendanceRequest, pk=pk, classroom=membership.classroom, is_active=True)
    try:
        submission = services.get_or_create_submission(student=request.user, request=req)
    except services.AttendanceError as e:
        messages.error(request, str(e))
        return redirect("my_attendance:list")
    locked = submission.status == AttendanceSubmission.Status.FINALIZED
    return render(request, "attendance/student_detail.html",
                  {"req": req, "submission": submission, "locked": locked})


@student_required
@require_POST
def student_add(request, pk):
    submission = get_object_or_404(AttendanceSubmission, pk=pk, student=request.user)
    try:
        services.add_images(student=request.user, submission=submission,
                            files=request.FILES.getlist("images"))
        messages.success(request, "تصاویر اضافه شدند.")
    except services.AttendanceError as e:
        messages.error(request, str(e))
    return redirect("my_attendance:detail", pk=submission.request_id)


@student_required
@require_POST
def student_remove(request, pk, image_id):
    submission = get_object_or_404(AttendanceSubmission, pk=pk, student=request.user)
    try:
        services.remove_image(student=request.user, submission=submission, image_id=image_id)
        messages.success(request, "تصویر حذف شد.")
    except services.AttendanceError as e:
        messages.error(request, str(e))
    return redirect("my_attendance:detail", pk=submission.request_id)


@student_required
@require_POST
def student_finalize(request, pk):
    submission = get_object_or_404(AttendanceSubmission, pk=pk, student=request.user)
    try:
        services.finalize(student=request.user, submission=submission)
        messages.success(request, "ثبت نهایی انجام شد. دیگر امکان ویرایش شخصی نیست.")
    except services.AttendanceError as e:
        messages.error(request, str(e))
    return redirect("my_attendance:detail", pk=submission.request_id)