"""آزمون‌ساز ترکیبی هوشمند — توسعه بخش ارزیابی‌های موجود معلم.

از TeacherScope برای ضد IDOR، از بانک سؤال question_bank برای انتخاب سؤال،
 و از مدل‌های موجود Assessment/AssessmentQuestion استفاده می‌کند.
"""
from django.contrib import messages
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from question_bank.constants import QuestionType, BankQuestionVisibility, MCQ_OPTION_COUNT
from question_bank.forms import BankQuestionFilterForm, OptionFormSet
from question_bank.models import BankQuestion
from question_bank.services import visible_questions_qs, filter_questions

from .audit import TeacherAuditService
from .constants import TeacherPermission, AssessmentStatus
from .decorators import teacher_scope_required, teacher_permission_required
from .exam_forms import AssessmentSettingsForm, ExamPrivateQuestionForm
from .models import Assessment, AssessmentQuestion


def _score_sum(assessment):
    return sum(aq.score for aq in assessment.questions.all())


def _next_order(assessment):
    return (assessment.questions.aggregate(Max('order'))['order__max'] or 0) + 1


def _require_draft(request, assessment):
    if assessment.status != AssessmentStatus.DRAFT:
        messages.error(request, 'این آزمون منتشر شده و قابل ویرایش نیست.')
        return False
    return True


def _apply_guest_defaults(assessment):
    """همه آزمون‌ها مهمان هستند: بدون کلاس/موضوع/کتاب/پودمان."""
    assessment.classroom = None
    assessment.topic = ''
    assessment.book = None
    assessment.module = None
    assessment.allow_guest_access = True
    assessment.guest_require_class_match = False



@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_CREATE)
def builder_new(request):
    if request.method == 'POST':
        form = AssessmentSettingsForm(request.POST)
        if form.is_valid():
            assessment = form.save(commit=False)
            assessment.teacher = request.user
            assessment.status = AssessmentStatus.DRAFT
            _apply_guest_defaults(assessment)
            assessment.save()
            TeacherAuditService.log(
                request, action='assessment_create', object_type='Assessment',
                object_id=assessment.id, classroom=None)
            messages.success(request, 'آزمون ایجاد شد. اکنون سؤالات را اضافه کنید.')
            return redirect('teacher:assessment_builder', assessment_id=assessment.id)
    else:
        form = AssessmentSettingsForm()
    return render(request, 'teacher/assessments/builder_settings.html',
                  {'form': form, 'is_new': True, 'title': 'آزمون هوشمند جدید'})


@teacher_scope_required
def builder(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if assessment.status != AssessmentStatus.DRAFT:
        messages.info(request, 'این آزمون منتشر شده است؛ جزئیات و لینک در صفحه آزمون نمایش داده می‌شود.')
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    selected = assessment.questions.select_related(
        'bank_question__module__book__school', 'question').order_by('order')
    selected_bank_ids = [aq.bank_question_id for aq in selected if aq.bank_question_id]

    # ✅ خط گمشده: سؤالات قابل‌مشاهده برای این معلم، منهای مواردی که قبلاً اضافه شده‌اند
    bank_qs = visible_questions_qs(request.user).exclude(id__in=selected_bank_ids)

    filter_form = BankQuestionFilterForm(request.GET or None, user=request.user)
    if filter_form.is_valid():
        bank_qs = filter_questions(bank_qs, filter_form.cleaned_data, request.user)

    # ✅ اسلایس فقط در انتها (بعد از فیلتر) + prefetch گزینه‌ها برای ردیف جزئیات قالب
    bank_qs = (bank_qs
               .select_related('module__book__school')
               .prefetch_related('options')
               .order_by('-created_at')[:100])

    score_sum = _score_sum(assessment)
    return render(request, 'teacher/assessments/builder.html', {
        'assessment': assessment, 'selected': selected, 'bank_questions': bank_qs,
        'filter_form': filter_form, 'score_sum': score_sum,
        'sum_ok': abs(score_sum - assessment.total_score) < 0.01,
        'title': 'آزمون‌ساز: ' + assessment.title,
    })


@teacher_scope_required
def builder_settings(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if not _require_draft(request, assessment):
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    if request.method == 'POST':
        form = AssessmentSettingsForm(request.POST, instance=assessment)
        if form.is_valid():
            assessment = form.save(commit=False)
            _apply_guest_defaults(assessment)
            assessment.save()
            messages.success(request, 'تنظیمات ذخیره شد.')
            return redirect('teacher:assessment_builder', assessment_id=assessment.id)
    else:
        form = AssessmentSettingsForm(instance=assessment)
    return render(request, 'teacher/assessments/builder_settings.html',
                  {'form': form, 'assessment': assessment, 'is_new': False,
                   'title': 'تنظیمات آزمون'})


@teacher_scope_required
@require_POST
def builder_add_bank(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if not _require_draft(request, assessment):
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    ids = request.POST.getlist('bank_questions')
    visible = visible_questions_qs(request.user)
    next_order = _next_order(assessment)
    added = 0
    for qid in ids:
        try:
            q = visible.get(id=qid)
        except (BankQuestion.DoesNotExist, ValueError):
            continue
        _, created = AssessmentQuestion.objects.get_or_create(
            assessment=assessment, bank_question=q,
            defaults={'order': next_order, 'score': q.suggested_score,
                      'difficulty': q.difficulty})
        if created:
            next_order += 1
            added += 1
    messages.success(request, f'{added} سؤال به آزمون اضافه شد.')
    return redirect('teacher:assessment_builder', assessment_id=assessment.id)


@teacher_scope_required
def builder_new_question(request, assessment_id):
    """سؤال اختصاصی ساده: بدون کتاب/پودمان/پایه/موضوع/دشواری/معیار."""
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if not _require_draft(request, assessment):
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    qtype = request.POST.get('question_type') or request.GET.get('type') or QuestionType.MCQ
    if qtype not in dict(QuestionType.CHOICES):
        qtype = QuestionType.MCQ
    if request.method == 'POST':
        form = ExamPrivateQuestionForm(request.POST, request.FILES)
        fs = (OptionFormSet(request.POST, prefix='options', instance=BankQuestion())
              if qtype == QuestionType.MCQ else None)
        form_valid = form.is_valid()
        fs_valid = fs.is_valid() if fs is not None else True
        if form_valid and fs_valid:
            question = form.save(commit=False)
            question.creator = request.user
            question.visibility = BankQuestionVisibility.PRIVATE
            question.module = None
            question.topic = ''
            question.save()
            if fs is not None:
                fs.instance = question
                fs.save()
            AssessmentQuestion.objects.create(
                assessment=assessment, bank_question=question,
                order=_next_order(assessment), score=question.suggested_score)
            messages.success(request, 'سؤال اختصاصی ساخته و به آزمون اضافه شد.')
            return redirect('teacher:assessment_builder', assessment_id=assessment.id)
    else:
        form = ExamPrivateQuestionForm(initial={'question_type': qtype})
        fs = (OptionFormSet(prefix='options', instance=BankQuestion(),
                            initial=[{'order': i} for i in range(1, MCQ_OPTION_COUNT + 1)])
              if qtype == QuestionType.MCQ else None)
    return render(request, 'teacher/assessments/builder_question.html', {
        'form': form, 'option_formset': fs, 'qtype': qtype,
        'is_create': True, 'assessment': assessment,
        'title': 'سؤال اختصاصی جدید',
    })


@teacher_scope_required
@require_POST
def builder_update_questions(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if not _require_draft(request, assessment):
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    for aq in assessment.questions.all():
        if request.POST.get(f'remove_{aq.id}'):
            aq.delete()
            continue
        fields = []
        score = request.POST.get(f'score_{aq.id}')
        order = request.POST.get(f'order_{aq.id}')
        if score:
            try:
                aq.score = float(score); fields.append('score')
            except ValueError:
                pass
        if order:
            try:
                aq.order = int(order); fields.append('order')
            except ValueError:
                pass
        if fields:
            aq.save(update_fields=fields)
    messages.success(request, 'سؤالات به‌روزرسانی شدند.')
    return redirect('teacher:assessment_builder', assessment_id=assessment.id)


@teacher_scope_required
@require_POST
def builder_remove_question(request, assessment_id, aq_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if not _require_draft(request, assessment):
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    aq = get_object_or_404(assessment.questions, id=aq_id)
    aq.delete()
    messages.success(request, 'سؤال از آزمون حذف شد.')
    return redirect('teacher:assessment_builder', assessment_id=assessment.id)


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_PUBLISH)
@require_POST
def builder_publish(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    if assessment.status != AssessmentStatus.DRAFT:
        messages.error(request, 'فقط پیش‌نویس قابل انتشار است.')
        return redirect('teacher:assessment_detail', assessment_id=assessment.id)
    questions = list(assessment.questions.all())
    if not questions:
        messages.error(request, 'آزمون حداقل به یک سؤال نیاز دارد.')
        return redirect('teacher:assessment_builder', assessment_id=assessment.id)
    score_sum = sum(aq.score for aq in questions)
    if abs(score_sum - assessment.total_score) > 0.01:
        messages.error(request,
            f'مجموع بارم سؤالات ({score_sum}) با نمره کل ({assessment.total_score}) برابر نیست.')
        return redirect('teacher:assessment_builder', assessment_id=assessment.id)
    assessment.status = AssessmentStatus.PUBLISHED
    if not assessment.start_time:
        assessment.start_time = timezone.now()
    assessment.save()
    assessment.ensure_public_token()
    TeacherAuditService.log(
        request, action='assessment_publish', object_type='Assessment',
        object_id=assessment.id, classroom=assessment.classroom)
    messages.success(request, 'آزمون منتشر شد. لینک اختصاصی آماده است.')
    return redirect('teacher:assessment_detail', assessment_id=assessment.id)