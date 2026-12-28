from django.contrib import messages
from django.contrib.auth import authenticate, login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts import services
from accounts.forms import StudentRegistrationForm, TeacherForm, TeacherPasswordResetForm
from accounts.models import User
from common.access import student_required, system_required


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = StudentRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.register_student(
            username=form.cleaned_data["username"],
            password=form.cleaned_data["password1"],
            first_name=form.cleaned_data["first_name"],
            last_name=form.cleaned_data["last_name"],
        )
        messages.success(request, "ثبت‌نام انجام شد. اکنون وارد شوید.")
        return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        ip = services.client_ip(request)
        if services.login_is_locked(username, ip):
            error = "تعداد تلاش‌های ناموفق زیاد بود. ۱۵ دقیقه دیگر تلاش کنید."
        else:
            user = authenticate(request, username=username, password=password)
            services.record_login_attempt(username, ip, successful=user is not None)
            if user is not None:
                login(request, user)
                if user.is_system_admin:
                    return redirect("system:teacher_list")
                return redirect("dashboard:home")
            error = "نام کاربری یا رمز عبور نادرست است."
    return render(request, "accounts/login.html", {"error": error})


@login_required
def password_change_view(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        if user.is_teacher:
            user.teacher_profile.must_change_password = False
            user.teacher_profile.save(update_fields=["must_change_password"])
        messages.success(request, "رمز عبور با موفقیت تغییر کرد.")
        return redirect("system:teacher_list" if user.is_system_admin else "dashboard:home")
    return render(request, "accounts/password_change.html", {"form": form})


# ───────── پنل مدیر سیستم: فقط مدیریت حساب معلمان ─────────

def _teacher_or_404(pk):
    return get_object_or_404(User, pk=pk, role=User.Role.TEACHER)


@system_required
def teacher_list(request):
    qs = User.objects.filter(role=User.Role.TEACHER).select_related("teacher_profile")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(username__icontains=q) | qs.filter(first_name__icontains=q) | qs.filter(last_name__icontains=q)
    return render(request, "system/teacher_list.html", {"teachers": qs.order_by("-date_joined"), "q": q})


@system_required
def teacher_create(request):
    form = TeacherForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.create_teacher(
            username=form.cleaned_data["username"],
            password=form.cleaned_data["password1"],
            first_name=form.cleaned_data["first_name"],
            last_name=form.cleaned_data["last_name"],
        )
        messages.success(request, "حساب معلم ایجاد شد. در اولین ورود باید رمز را تغییر دهد.")
        return redirect("system:teacher_list")
    return render(request, "system/teacher_form.html", {"form": form, "title": "ایجاد معلم"})


@system_required
def teacher_edit(request, pk):
    teacher = _teacher_or_404(pk)
    form = TeacherForm(request.POST or None, instance=teacher)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "اطلاعات معلم به‌روزرسانی شد.")
        return redirect("system:teacher_list")
    return render(request, "system/teacher_form.html", {"form": form, "title": "ویرایش معلم", "teacher": teacher})


@system_required
@require_POST
def teacher_toggle(request, pk):
    teacher = _teacher_or_404(pk)
    services.set_teacher_active(teacher=teacher, active=not teacher.is_active)
    messages.success(request, "وضعیت حساب تغییر کرد.")
    return redirect("system:teacher_list")


@system_required
def teacher_delete(request, pk):
    teacher = _teacher_or_404(pk)
    if request.method == "POST":
        services.soft_delete_teacher(teacher=teacher)
        messages.success(request, "معلم غیرفعال شد؛ سوابق آموزشی حفظ شده است.")
        return redirect("system:teacher_list")
    return render(request, "system/confirm_delete.html", {"teacher": teacher})


@system_required
def teacher_password(request, pk):
    teacher = _teacher_or_404(pk)
    form = TeacherPasswordResetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.reset_teacher_password(teacher=teacher, new_password=form.cleaned_data["new_password1"])
        messages.success(request, "رمز عبور بازنشانی شد؛ معلم در ورود بعدی باید آن را تغییر دهد.")
        return redirect("system:teacher_list")
    return render(request, "system/teacher_password.html", {"form": form, "teacher": teacher})


@system_required
@require_POST
def teacher_release(request, pk):
    teacher = _teacher_or_404(pk)
    count = services.release_students(actor=request.user, teacher=teacher)
    messages.success(request, f"{count} دانش‌آموز آزاد شد و می‌تواند معلم/کلاس جدید انتخاب کند.")
    return redirect("system:teacher_list")