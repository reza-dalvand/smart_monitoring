"""سرویس‌های بانک سؤال: محدودسازی دسترسی، فیلتر و ذخیره امن."""
from django.db import transaction
from django.db.models import Q

from .constants import BankQuestionStatus, BankQuestionVisibility
from .models import BankQuestion
from .permissions import is_bank_manager, is_bank_designer, is_bank_reviewer


def visible_questions_qs(user):
    """مدیر/بازبین: همه. طراح و معلم: سؤالات عمومی تأییدشده + سؤالات خودشان."""
    if is_bank_reviewer(user):
        return BankQuestion.objects.all()
    public_approved = Q(
        status=BankQuestionStatus.APPROVED,
        visibility=BankQuestionVisibility.PUBLIC,
    )
    own = Q(creator=user)
    return BankQuestion.objects.filter(public_approved | own)


def filter_questions(qs, data, user):
    q = (data.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(text__icontains=q) | Q(topic__icontains=q))
    if data.get('school'):
        qs = qs.filter(module__book__school=data['school'])
    if data.get('field'):
        qs = qs.filter(module__book__field=data['field'])
    if data.get('grade'):
        qs = qs.filter(module__book__grade=data['grade'])
    if data.get('book'):
        qs = qs.filter(module__book=data['book'])
    if data.get('module'):
        qs = qs.filter(module=data['module'])
    if data.get('question_type'):
        qs = qs.filter(question_type=data['question_type'])
    if data.get('difficulty'):
        qs = qs.filter(difficulty=data['difficulty'])
    if is_bank_manager(user) or is_bank_designer(user):
        if data.get('status'):
            qs = qs.filter(status=data['status'])
        if data.get('visibility'):
            qs = qs.filter(visibility=data['visibility'])
        if data.get('mine'):
            qs = qs.filter(creator=user)
    return qs.select_related('module__book__school', 'creator')


@transaction.atomic
def save_question(form, option_formset, rubric_formset, user, is_create):
    question = form.save(commit=False)
    if is_create:
        question.creator = user
    if not (is_bank_manager(user) or is_bank_designer(user)):
        question.visibility = BankQuestionVisibility.PRIVATE
    if (not is_create and question.status == BankQuestionStatus.APPROVED
            and not is_bank_reviewer(user)):
        question.status = BankQuestionStatus.DRAFT
    question.save()
    if question.is_mcq:
        if option_formset is not None:
            option_formset.instance = question
            option_formset.save()
    else:
        if rubric_formset is not None:
            rubric_formset.instance = question
            rubric_formset.save()
    return question


# ──────────────────────────────────────────────────────────
#  Helperهای قابل‌استفاده مجدد برای ساخت/ویرایش سؤال
#  (هم توسط question_bank.views و هم آزمون‌ساز teacher استفاده می‌شود)
# ──────────────────────────────────────────────────────────
def build_question_forms(request, qtype, instance):
    from .constants import QuestionType, MCQ_OPTION_COUNT
    from .forms import BankQuestionForm, OptionFormSet, RubricFormSet
    from .models import BankQuestion
    is_post = request.method == 'POST'
    has_pk = instance is not None and instance.pk
    form_kwargs = {'user': request.user}
    fs_kwargs = {'prefix': 'options'}
    rfs_kwargs = {'prefix': 'rubrics'}
    if has_pk:
        form_kwargs['instance'] = instance
        fs_kwargs['instance'] = instance
        rfs_kwargs['instance'] = instance
    else:
        fs_kwargs['instance'] = BankQuestion()
        rfs_kwargs['instance'] = BankQuestion()
    if is_post:
        form = BankQuestionForm(request.POST, request.FILES, **form_kwargs)
        fs = OptionFormSet(request.POST, **fs_kwargs) if qtype == QuestionType.MCQ else None
        rfs = RubricFormSet(request.POST, **rfs_kwargs) if qtype == QuestionType.ESSAY else None
    else:
        if not has_pk:
            form_kwargs['initial'] = {'question_type': qtype}
        form = BankQuestionForm(**form_kwargs)
        fs = None
        if qtype == QuestionType.MCQ:
            if not has_pk:
                fs_kwargs['initial'] = [{'order': i} for i in range(1, MCQ_OPTION_COUNT + 1)]
            fs = OptionFormSet(**fs_kwargs)
        rfs = RubricFormSet(**rfs_kwargs) if qtype == QuestionType.ESSAY else None
    return form, fs, rfs


def validate_and_save_question(request, qtype, instance):
    """در صورت موفقیت (question, form, fs, rfs) وگرنه (None, form, fs, rfs)."""
    from .constants import QuestionType
    is_create = instance is None
    form, fs, rfs = build_question_forms(request, qtype, instance)
    if request.method != 'POST':
        return None, form, fs, rfs
    form_valid = form.is_valid()
    fs_valid = fs.is_valid() if fs is not None else True
    rfs_valid = rfs.is_valid() if rfs is not None else True
    essay_errors = []
    if qtype == QuestionType.ESSAY and form_valid and rfs_valid:
        if not (form.cleaned_data.get('standard_answer') or '').strip():
            essay_errors.append('پاسخ استاندارد برای سؤال تشریحی الزامی است.')
        rubrics = [f.cleaned_data for f in rfs.forms
                   if f.cleaned_data and not f.cleaned_data.get('DELETE')
                   and f.cleaned_data.get('title')]
        if not rubrics:
            essay_errors.append('حداقل یک معیار تصحیح (بارم‌بندی) لازم است.')
        else:
            total = sum((r.get('max_score') or 0) for r in rubrics)
            suggested = form.cleaned_data.get('suggested_score') or 0
            if abs(total - suggested) > 0.01:
                essay_errors.append('مجموع بارم معیارها باید برابر بارم پیشنهادی سؤال باشد.')
    if form_valid and fs_valid and rfs_valid and not essay_errors:
        question = save_question(form, fs, rfs, request.user, is_create)
        return question, form, fs, rfs
    for e in essay_errors:
        form.add_error(None, e)
    return None, form, fs, rfs