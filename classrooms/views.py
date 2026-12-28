from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from classrooms import services
from classrooms.forms import ClassroomForm
from classrooms.models import Classroom, ClassroomMembership
from common.access import student_required, teacher_required


def _my_classroom(user, pk):
    # scoped lookup ⇒ ضد IDOR: معلم فقط کلاس خودش
    return get_object_or_404(Classroom, pk=pk, teacher=user)


# ───────── پنل معلم: مدیریت کلاس‌ها ─────────

@teacher_required
def class_list(request):
    qs = services.teacher_classes(request.user)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(name__icontains=q)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "classrooms/list.html", {"page": page, "q": q})


@teacher_required
def class_create(request):
    form = ClassroomForm(request.POST or None, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        services.create_classroom(teacher=request.user, name=form.cleaned_data["name"],
                                  description=form.cleaned_data["description"])
        messages.success(request, "کلاس ایجاد شد.")
        return redirect("classrooms:list")
    return render(request, "classrooms/form.html", {"form": form, "title": "ایجاد کلاس جدید"})


@teacher_required
def class_edit(request, pk):
    classroom = _my_classroom(request.user, pk)
    form = ClassroomForm(request.POST or None, instance=classroom, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        services.update_classroom(classroom=classroom, name=form.cleaned_data["name"],
                                  description=form.cleaned_data["description"])
        messages.success(request, "کلاس به‌روزرسانی شد.")
        return redirect("classrooms:detail", pk=classroom.pk)
    return render(request, "classrooms/form.html",
                  {"form": form, "title": "ویرایش کلاس", "classroom": classroom})


@teacher_required
def class_detail(request, pk):
    classroom = _my_classroom(request.user, pk)
    members = (classroom.memberships.filter(status=ClassroomMembership.Status.ACTIVE)
               .select_related("student").order_by("student__first_name", "student__last_name"))
    page = Paginator(members, 25).get_page(request.GET.get("page"))
    return render(request, "classrooms/detail.html",
                  {"classroom": classroom, "page": page,
                   "has_records": services.classroom_has_records(classroom)})


@teacher_required
@require_POST
def class_toggle(request, pk):
    classroom = _my_classroom(request.user, pk)
    services.set_classroom_active(classroom=classroom, active=not classroom.is_active)
    messages.success(request, "وضعیت کلاس تغییر کرد.")
    return redirect("classrooms:list")


@teacher_required
def class_delete(request, pk):
    classroom = _my_classroom(request.user, pk)
    has_records = services.classroom_has_records(classroom)
    if request.method == "POST":
        result = services.delete_classroom(classroom=classroom)
        messages.success(request, "کلاس حذف شد." if result == "deleted"
                         else "کلاس دارای سابقه است؛ به‌جای حذف، غیرفعال شد.")
        return redirect("classrooms:list")
    return render(request, "classrooms/confirm_delete.html",
                  {"classroom": classroom, "has_records": has_records})


@teacher_required
def student_remove(request, pk, student_pk):
    classroom = _my_classroom(request.user, pk)
    membership = get_object_or_404(ClassroomMembership, classroom=classroom,
                                   student_id=student_pk, status=ClassroomMembership.Status.ACTIVE)
    if request.method == "POST":
        try:
            services.remove_student(actor=request.user, classroom=classroom, student=membership.student)
            messages.success(request, "دانش‌آموز از کلاس حذف شد و می‌تواند دوباره انتخاب کند.")
        except services.ClassroomError as e:
            messages.error(request, str(e))
        return redirect("classrooms:detail", pk=classroom.pk)
    return render(request, "classrooms/confirm_remove.html",
                  {"classroom": classroom, "membership": membership})


# ───────── دانش‌آموز: انتخاب معلم و کلاس ─────────

@student_required
def onboarding_teachers(request):
    state = services.onboarding_state(request.user)
    if state == "member":
        return redirect("dashboard:home")
    if state == "suspended":
        return render(request, "onboarding/suspended.html",
                      {"membership": services.get_suspended_membership(request.user)})
    page = Paginator(services.active_teachers(), 24).get_page(request.GET.get("page"))
    return render(request, "onboarding/teachers.html", {"page": page})


@student_required
def onboarding_classes(request, teacher_pk):
    state = services.onboarding_state(request.user)
    if state == "member":
        return redirect("dashboard:home")
    if state == "suspended":
        return redirect("onboarding:teachers")
    teacher = get_object_or_404(services.active_teachers(), pk=teacher_pk)
    classes = Classroom.objects.filter(teacher=teacher, is_active=True).order_by("name")
    return render(request, "onboarding/classes.html", {"teacher": teacher, "classes": classes})


@student_required
def onboarding_join(request, classroom_pk):
    state = services.onboarding_state(request.user)
    if state == "member":
        return redirect("dashboard:home")
    if state == "suspended":
        return redirect("onboarding:teachers")
    classroom = get_object_or_404(Classroom.objects.select_related("teacher"),
                                  pk=classroom_pk, is_active=True)
    if request.method == "POST":
        try:
            services.join_classroom(student=request.user, classroom=classroom)
            messages.success(request, "عضویت شما در کلاس ثبت شد.")
            return redirect("dashboard:home")
        except services.ClassroomError as e:
            messages.error(request, str(e))
            return redirect("onboarding:teachers")
    return render(request, "onboarding/confirm_join.html", {"classroom": classroom})