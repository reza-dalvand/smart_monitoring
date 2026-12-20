"""ویوهای بانک سؤال تخصصی — دسترسی از طریق permissions و scope."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .constants import QuestionType, BankQuestionStatus, MCQ_OPTION_COUNT
from .forms import BankQuestionFilterForm, BankQuestionForm, OptionFormSet, RubricFormSet
from .models import BankQuestion, CurriculumBook, CurriculumModule
from .permissions import (
    bank_access_required, can_edit_bank_question, can_view_answers,
    is_bank_reviewer, is_bank_manager, is_bank_designer, has_bank_access,
)
from .services import (
    build_question_forms as _build_forms,
    validate_and_save_question as _validate_and_save,
    visible_questions_qs, filter_questions, save_question
)

@bank_access_required
def bank_list(request):
    form = BankQuestionFilterForm(request.GET or None, user=request.user)
    qs = visible_questions_qs(request.user)
    if form.is_valid():
        qs = filter_questions(qs, form.cleaned_data, request.user)
    qs = qs.order_by('-created_at')
    page = Paginator(qs, 12).get_page(request.GET.get('page'))
    return render(request, 'question_bank/bank_list.html', {
        'form': form, 'page': page,
        'can_create': has_bank_access(request.user),
        'is_privileged': is_bank_manager(request.user) or is_bank_designer(request.user),
    })


@bank_access_required
def question_detail(request, pk):
    question = get_object_or_404(
        visible_questions_qs(request.user).select_related('module__book__school', 'creator'), pk=pk)
    return render(request, 'question_bank/question_detail.html', {
        'q': question,
        'can_view_answers': can_view_answers(request.user, question),
        'can_edit': can_edit_bank_question(request.user, question),
        'is_reviewer': is_bank_reviewer(request.user),
        'approval_errors': question.approval_errors() if is_bank_reviewer(request.user) else [],
    })


@bank_access_required
def question_create(request):
    qtype = request.POST.get('question_type') or request.GET.get('type') or QuestionType.MCQ
    if qtype not in dict(QuestionType.CHOICES):
        qtype = QuestionType.MCQ
    question, form, fs, rfs = _validate_and_save(request, qtype, None)
    if question is not None:
        messages.success(request, 'سؤال با موفقیت ثبت شد.')
        return redirect('question_bank:detail', pk=question.pk)
    return render(request, 'question_bank/question_form.html', {
        'form': form, 'option_formset': fs, 'rubric_formset': rfs,
        'qtype': qtype, 'is_create': True,
        'is_privileged': is_bank_manager(request.user) or is_bank_designer(request.user),
    })


@bank_access_required
def question_edit(request, pk):
    question = get_object_or_404(visible_questions_qs(request.user), pk=pk)
    if not can_edit_bank_question(request.user, question):
        messages.error(request, 'شما مجوز ویرایش این سؤال را ندارید.')
        return redirect('question_bank:detail', pk=pk)
    qtype = question.question_type
    saved, form, fs, rfs = _validate_and_save(request, qtype, question)
    if saved is not None:
        messages.success(request, 'تغییرات ذخیره شد.')
        return redirect('question_bank:detail', pk=saved.pk)
    return render(request, 'question_bank/question_form.html', {
        'form': form, 'option_formset': fs, 'rubric_formset': rfs,
        'qtype': qtype, 'is_create': False, 'question': question,
        'is_privileged': is_bank_manager(request.user) or is_bank_designer(request.user),
    })


@bank_access_required
def question_delete(request, pk):
    question = get_object_or_404(visible_questions_qs(request.user), pk=pk)
    if not can_edit_bank_question(request.user, question):
        messages.error(request, 'شما مجوز حذف این سؤال را ندارید.')
        return redirect('question_bank:detail', pk=pk)
    if question.assessment_links.exists():
        messages.error(request, 'این سؤال در آزمون‌ها استفاده شده و قابل حذف نیست.')
        return redirect('question_bank:detail', pk=pk)
    if request.method == 'POST':
        question.delete()
        messages.success(request, 'سؤال حذف شد.')
        return redirect('question_bank:list')
    return render(request, 'question_bank/question_confirm_delete.html', {'q': question})


@bank_access_required
@require_POST
def question_review(request, pk):
    question = get_object_or_404(visible_questions_qs(request.user), pk=pk)
    if not is_bank_reviewer(request.user):
        messages.error(request, 'شما مجوز تأیید/رد سؤالات را ندارید.')
        return redirect('question_bank:detail', pk=pk)
    action = request.POST.get('action')
    if action == 'approve':
        errors = question.approval_errors()
        if errors:
            messages.error(request, ' / '.join(errors))
            return redirect('question_bank:detail', pk=pk)
        question.status = BankQuestionStatus.APPROVED
        question.approved_by = request.user
        question.approved_at = timezone.now()
        question.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
        messages.success(request, 'سؤال تأیید شد.')
    elif action == 'reject':
        question.status = BankQuestionStatus.REJECTED
        question.save(update_fields=['status', 'updated_at'])
        messages.success(request, 'سؤال رد شد.')
    return redirect('question_bank:detail', pk=pk)


@bank_access_required
def api_books_by_grade(request):
    grade = request.GET.get('grade', '')
    books = CurriculumBook.objects.filter(is_active=True)
    if grade:
        books = books.filter(grade=grade)
    return JsonResponse({'books': [
        {'id': b.id, 'title': b.title, 'grade': b.grade} for b in books
    ]})


@bank_access_required
def api_modules_by_book(request):
    book_id = request.GET.get('book', '')
    modules = CurriculumModule.objects.filter(is_active=True)
    if book_id:
        modules = modules.filter(book_id=book_id)
    return JsonResponse({'modules': [
        {'id': m.id, 'number': m.number, 'title': m.title} for m in modules
    ]})