"""دسترسی‌های بانک سؤال — بر پایه Group/Permission موجود جنگو (الگوی teacher/decorators.py)."""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

from .constants import DESIGNER_GROUP_NAME


def is_bank_manager(user):
    if not user.is_authenticated:
        return False
    return (
        user.is_superuser or user.is_staff
        or user.has_perm('question_bank.manage_bank')
    )


def is_bank_reviewer(user):
    if not user.is_authenticated:
        return False
    return is_bank_manager(user) or user.has_perm('question_bank.review_bank_question')


def is_bank_designer(user):
    if not user.is_authenticated:
        return False
    if is_bank_manager(user):
        return True
    return (
        user.groups.filter(name=DESIGNER_GROUP_NAME).exists()
        or user.has_perm('question_bank.add_bankquestion')
    )


def can_edit_bank_question(user, question):
    """مدیر: همه. طراح/معلم: فقط سؤالات خودش. معلم هرگز پاسخ استاندارد سؤال عمومی را تغییر نمی‌دهد."""
    if is_bank_manager(user):
        return True
    if question.creator_id == user.id:
        return is_bank_designer(user) or user.role == 'teacher'
    return False


def bank_designer_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not is_bank_designer(request.user):
            messages.error(request, 'دسترسی غیرمجاز. این بخش مخصوص تیم طراحی سؤال است.')
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return wrapper


def bank_manager_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not is_bank_manager(request.user):
            messages.error(request, 'دسترسی غیرمجاز. این بخش مخصوص مدیر سامانه است.')
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return wrapper


def has_bank_access(user):
    """دسترسی مشاهده بانک: مدیر، طراح، معلم. دانش‌آموز و سایر نقش‌ها دسترسی ندارند."""
    if not user.is_authenticated:
        return False
    if is_bank_manager(user) or is_bank_designer(user):
        return True
    return getattr(user, 'role', None) == 'teacher'


def can_view_answers(user, question):
    """پاسخ صحیح / پاسخ استاندارد / معیارها فقط برای کاربران مجاز."""
    if is_bank_manager(user) or is_bank_reviewer(user):
        return True
    return question.creator_id == user.id


def bank_access_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if not has_bank_access(request.user):
            messages.error(request, 'دسترسی به بانک سؤالات برای شما مجاز نیست.')
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return wrapper