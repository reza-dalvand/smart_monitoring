"""سرویس‌های برگزاری آزمون: چرخه تلاش، ذخیره idempotent پاسخ، نظارت، تصحیح چهارگزینه‌ای.

نکته امنیتی: پاسخ صحیح/پاسخ استاندارد/معیارها هرگز به مرورگر ارسال نمی‌شوند.
محدودیت دفعات برای دانش‌آموز واردشده سمت دیتابیس و برای مهمان سمت session است
(برای مهمان بدون حساب، محدودیت هویتی قطعی ممکن نیست — best-effort).
"""
import random

from django.db import transaction
from django.utils import timezone

from question_bank.constants import QuestionType
from teacher.constants import (
    ExamAttemptStatus, AnswerGradingStatus, MonitoringEventType,
)
from teacher.models import (
    Assessment, AssessmentAttempt, AssessmentAnswer, AssessmentMonitoringEvent,
)

OUTGOING = {MonitoringEventType.HIDDEN}
RETURNING = {MonitoringEventType.VISIBLE, MonitoringEventType.FOCUS}


class AttemptLimitReached(Exception):
    pass


def _key(assessment_id, suffix):
    return f'exam_{suffix}_{assessment_id}'


def get_assessment_by_token(token):
    return (Assessment.objects.filter(public_token=token)
            .select_related('classroom', 'book', 'module').first())


def _is_student(user):
    return user.is_authenticated and getattr(user, 'role', None) == 'student'


def get_active_attempt(request, assessment):
    if _is_student(request.user):
        att = AssessmentAttempt.objects.filter(
            assessment=assessment, student=request.user,
            status=ExamAttemptStatus.IN_PROGRESS).first()
        if att:
            request.session[_key(assessment.id, 'attempt')] = att.session_key
            return att
    sk = request.session.get(_key(assessment.id, 'attempt'))
    if not sk:
        return None
    return AssessmentAttempt.objects.filter(
        assessment=assessment, session_key=sk,
        status=ExamAttemptStatus.IN_PROGRESS).first()


def count_attempts(request, assessment):
    if _is_student(request.user):
        return AssessmentAttempt.objects.filter(
            assessment=assessment, student=request.user).count()
    return len(request.session.get(_key(assessment.id, 'history'), []))


def start_attempt(request, assessment, first_name, last_name, class_name):
    existing = get_active_attempt(request, assessment)
    if existing:
        return existing  # resume — شمارش تلاش تغییر نمی‌کند
    used = count_attempts(request, assessment)
    if used >= assessment.max_attempts:
        raise AttemptLimitReached()
    attempt = AssessmentAttempt.objects.create(
        assessment=assessment,
        student=request.user if _is_student(request.user) else None,
        first_name=first_name, last_name=last_name, class_name=class_name,
        attempt_number=used + 1)
    request.session[_key(assessment.id, 'attempt')] = attempt.session_key
    hist = request.session.get(_key(assessment.id, 'history'), [])
    hist.append(attempt.session_key)
    request.session[_key(assessment.id, 'history')] = hist
    request.session.modified = True
    return attempt


def ordered_questions(assessment, attempt):
    aqs = list(assessment.questions.select_related(
        'bank_question__module__book', 'question').order_by('order'))
    if assessment.randomize_questions:
        random.Random(attempt.session_key).shuffle(aqs)  # پایدار per attempt
    return aqs


def build_display_questions(aqs):
    """فقط داده مجاز برای مرورگر — بدون is_correct/standard_answer/rubric.
    عکس سؤال (اگر داشته باشد) به‌صورت URL به مرورگر داده می‌شود.
    """
    data = []
    for aq in aqs:
        if aq.bank_question_id:
            bq = aq.bank_question
            image_url = bq.image.url if getattr(bq, 'image', None) else None
            if bq.question_type == QuestionType.MCQ:
                data.append({'id': aq.id, 'type': 'mcq', 'source': 'bank', 'text': bq.text,
                             'image': image_url,
                             'options': [{'id': o.id, 'order': o.order, 'text': o.text}
                                         for o in bq.options.all()]})
            else:
                data.append({'id': aq.id, 'type': 'essay', 'source': 'bank', 'text': bq.text,
                             'image': image_url})
        elif aq.question_id:
            q = aq.question
            data.append({'id': aq.id, 'type': 'mcq', 'source': 'legacy', 'text': q.text,
                         'legacy': [{'key': k, 'text': getattr(q, 'choice_' + k, '')} for k in 'abcd']})
    return data


def saved_answers_map(attempt):
    return {str(a.assessment_question_id): {
                'option': a.selected_option_id, 'choice': a.selected_choice, 'text': a.text_answer}
            for a in attempt.answers.all()}


@transaction.atomic
def save_answers(assessment, attempt, answers):
    if attempt.status != ExamAttemptStatus.IN_PROGRESS:
        return 0
    saved = 0
    for item in answers:
        try:
            qid = int(item.get('question'))
        except (TypeError, ValueError):
            continue
        aq = assessment.questions.filter(id=qid).select_related('bank_question').first()
        if not aq:
            continue
        if aq.bank_question_id and aq.bank_question.question_type == QuestionType.MCQ:
            opt = None
            if item.get('option'):
                opt = aq.bank_question.options.filter(id=item['option']).first()
            defaults = {'selected_option': opt, 'selected_choice': '', 'text_answer': ''}
        elif aq.bank_question_id:
            defaults = {'text_answer': (item.get('text') or '')[:20000],
                        'selected_option': None, 'selected_choice': ''}
        else:
            defaults = {'selected_choice': (item.get('choice') or '')[:1],
                        'selected_option': None, 'text_answer': ''}
        AssessmentAnswer.objects.update_or_create(
            attempt=attempt, assessment_question=aq, defaults=defaults)
        saved += 1
    return saved


@transaction.atomic
def record_event(attempt, event_type, event_uid, meta=None):
    res = {'recorded': False, 'exit_count': attempt.exit_count,
           'flagged': attempt.flagged, 'warn': False, 'auto_submitted': False}
    if not event_uid or event_type not in dict(MonitoringEventType.CHOICES):
        return res
    obj, created = AssessmentMonitoringEvent.objects.get_or_create(
        attempt=attempt, event_uid=event_uid,
        defaults={'event_type': event_type, 'meta': meta or {}})
    if not created:
        return res  # dedup
    res['recorded'] = True
    now = timezone.now()
    if event_type in OUTGOING:
        attempt.exit_count += 1
        attempt.last_exit_at = now
        if not attempt.first_exit_at:
            attempt.first_exit_at = now
        if attempt.exit_count >= attempt.assessment.exit_flag_threshold:
            attempt.flagged = True
        attempt.save(update_fields=['exit_count', 'last_exit_at', 'first_exit_at', 'flagged', 'updated_at'])
    elif event_type in RETURNING:
        last_out = attempt.monitoring_events.filter(
            event_type__in=OUTGOING).order_by('-received_at').first()
        if last_out:
            delta = max(0.0, (now - last_out.received_at).total_seconds())
            obj.duration_seconds = delta
            obj.save(update_fields=['duration_seconds'])
            attempt.total_exit_seconds += delta
            attempt.save(update_fields=['total_exit_seconds', 'updated_at'])
    if (attempt.assessment.auto_submit_on_violation
            and attempt.exit_count > attempt.assessment.max_allowed_exits):
        finalize_attempt(attempt, auto=True)
        res['auto_submitted'] = True
    res['exit_count'] = attempt.exit_count
    res['flagged'] = attempt.flagged
    res['warn'] = attempt.assessment.show_exit_warning
    return res


@transaction.atomic
def finalize_attempt(attempt, auto=False):
    attempt = AssessmentAttempt.objects.get(pk=attempt.pk)
    if attempt.status != ExamAttemptStatus.IN_PROGRESS:
        return attempt  # جلوگیری از ارسال/تصحیح مجدد
    mcq_total = 0.0
    has_essay = False
    for ans in attempt.answers.select_related(
            'assessment_question__bank_question', 'assessment_question__question', 'selected_option'):
        aq = ans.assessment_question
        if aq.question_type == QuestionType.MCQ:
            if aq.bank_question_id:
                correct = bool(ans.selected_option and ans.selected_option.is_correct)
            else:
                # فیلد Question (legacy) در dashboard.models، نامش correct_answer است.
                correct = bool(ans.selected_choice and
                               ans.selected_choice == getattr(aq.question, 'correct_answer', None))
            ans.is_correct = correct
            ans.auto_score = aq.score if correct else 0.0
            ans.grading_status = AnswerGradingStatus.NOT_REQUIRED
            ans.save(update_fields=['is_correct', 'auto_score', 'grading_status', 'updated_at'])
            mcq_total += ans.auto_score
        else:
            # پاسخ تشریحی خالی: خودکار صفر، بدون تماس با AI.
            if not (ans.text_answer or '').strip():
                ans.auto_score = 0.0
                ans.ai_score = 0.0
                ans.grading_status = AnswerGradingStatus.COMPLETED
                ans.save(update_fields=['auto_score', 'ai_score', 'grading_status', 'updated_at'])
            else:
                has_essay = True
                ans.grading_status = AnswerGradingStatus.PENDING  # AI در مرحله ۵
                ans.save(update_fields=['grading_status', 'updated_at'])
    attempt.auto_score = mcq_total
    attempt.final_score = mcq_total  # تشریحی در مرحله ۵ اضافه می‌شود
    attempt.status = ExamAttemptStatus.AUTO_SUBMITTED if auto else ExamAttemptStatus.SUBMITTED
    attempt.submitted_at = timezone.now()
    attempt.grading_status = AnswerGradingStatus.PENDING if has_essay else AnswerGradingStatus.COMPLETED
    attempt.save()
    return attempt