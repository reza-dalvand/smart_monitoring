"""سرویس تصحیح هوشمند پاسخ تشریحی — مستقل از تولید سؤال و تشخیص چهره."""
import logging

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from question_bank.constants import QuestionType
from teacher.constants import AnswerGradingStatus, GradeSource, ExamAttemptStatus
from teacher.models import AssessmentAnswer, AssessmentAttempt, AssessmentAnswerGradeLog
from .client import AIGradingClient, GradingClientError
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .schemas import extract_json, validate_grading, GradingValidationError

logger = logging.getLogger(__name__)


class AIGradingService:
    def __init__(self, config=None):
        self.config = config or settings.AI_ESSAY_GRADING
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = AIGradingClient(self.config)
        return self._client

    def grade_answer(self, answer_id):
        lock_key = f'ai_grade_answer_{answer_id}'
        if not cache.add(lock_key, '1', timeout=180):
            return None  # در حال پردازش توسط درخواست دیگر — جلوگیری از ارسال تکراری
        try:
            return self._grade_answer_locked(answer_id)
        finally:
            cache.delete(lock_key)

    def _grade_answer_locked(self, answer_id):
        answer = AssessmentAnswer.objects.select_related(
            'assessment_question__bank_question', 'attempt__assessment').filter(id=answer_id).first()
        if answer is None:
            return None
        aq = answer.assessment_question
        if not aq.bank_question_id or aq.bank_question.question_type != QuestionType.ESSAY:
            return None  # چهارگزینه‌ای با AI تصحیح نمی‌شود
        if answer.attempt.status not in (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED):
            return None
        if answer.grading_status in (AnswerGradingStatus.PROCESSING, AnswerGradingStatus.COMPLETED,
                                     AnswerGradingStatus.NEEDS_REVIEW):
            return answer
        if answer.grading_attempts >= self.config.get('MAX_GRADING_ATTEMPTS', 3):
            return answer

        answer.grading_status = AnswerGradingStatus.PROCESSING
        answer.grading_attempts += 1
        answer.save(update_fields=['grading_status', 'grading_attempts', 'updated_at'])

        bq = aq.bank_question
        rubrics = [{'title': r.title, 'expected_concept': r.expected_concept, 'max_score': r.max_score}
                   for r in bq.rubrics.all()]
        user_prompt = build_user_prompt(bq.text, bq.standard_answer, rubrics, aq.score, answer.text_answer)
        old = answer.ai_score
        try:
            raw = self.client.complete(SYSTEM_PROMPT, user_prompt)
            data = validate_grading(extract_json(raw), aq.score, rubrics)
        except (GradingClientError, GradingValidationError) as e:
            answer.grading_status = AnswerGradingStatus.FAILED
            answer.last_grading_error = str(e)[:2000]
            answer.save(update_fields=['grading_status', 'last_grading_error', 'updated_at'])
            logger.warning('AI grading failed answer=%s: %s', answer_id, e)
            return answer

        threshold = self.config.get('CONFIDENCE_REVIEW_THRESHOLD', 0.7)
        needs = data['needs_teacher_review'] or data['confidence'] < threshold
        answer.ai_score = data['score']
        answer.ai_feedback = data
        answer.ai_confidence = data['confidence']
        answer.needs_teacher_review = needs
        answer.grading_status = AnswerGradingStatus.NEEDS_REVIEW if needs else AnswerGradingStatus.COMPLETED
        answer.last_grading_error = ''
        answer.save(update_fields=['ai_score', 'ai_feedback', 'ai_confidence', 'needs_teacher_review',
                                   'grading_status', 'last_grading_error', 'updated_at'])
        AssessmentAnswerGradeLog.objects.create(
            answer=answer, source=GradeSource.AI, old_score=old, new_score=data['score'],
            note='تصحیح هوش مصنوعی')
        recompute_attempt(answer.attempt)
        return answer

    def grade_attempt(self, attempt_id):
        attempt = AssessmentAttempt.objects.filter(id=attempt_id).first()
        if not attempt:
            return
        ids = list(attempt.answers.filter(
            grading_status__in=[AnswerGradingStatus.PENDING, AnswerGradingStatus.FAILED]
        ).values_list('id', flat=True))
        for aid in ids:
            self.grade_answer(aid)
        recompute_attempt(attempt)


def recompute_attempt(attempt):
    """بازمحاسبه نمرات و وضعیت تصحیح یک تلاش (پس از AI یا تأیید معلم)."""
    auto = ai_total = final = 0.0
    statuses = []
    for a in attempt.answers.select_related('assessment_question'):
        if a.auto_score is not None:
            auto += a.auto_score
        if a.ai_score is not None and a.grading_status in (
                AnswerGradingStatus.COMPLETED, AnswerGradingStatus.NEEDS_REVIEW):
            ai_total += a.ai_score
        fs = a.final_score
        if fs is not None:
            final += fs
        statuses.append(a.grading_status)
    attempt.auto_score = auto
    attempt.ai_score = ai_total
    attempt.final_score = final
    if any(s in (AnswerGradingStatus.PENDING, AnswerGradingStatus.PROCESSING) for s in statuses):
        attempt.grading_status = AnswerGradingStatus.PENDING
    elif any(s == AnswerGradingStatus.FAILED for s in statuses):
        attempt.grading_status = AnswerGradingStatus.FAILED
    elif any(s == AnswerGradingStatus.NEEDS_REVIEW for s in statuses):
        attempt.grading_status = AnswerGradingStatus.NEEDS_REVIEW
    else:
        attempt.grading_status = AnswerGradingStatus.COMPLETED
    attempt.save(update_fields=['auto_score', 'ai_score', 'final_score', 'grading_status', 'updated_at'])


def trigger_grading_async(attempt_id):
    """پردازش پس‌زمینه سبک بدون Celery/Redis. برای تولید انبوه از دستور مدیریتی/cron استفاده شود."""
    import threading
    from django.db import connections

    def _run():
        try:
            AIGradingService().grade_attempt(attempt_id)
        except Exception:  # noqa: BLE001
            logger.exception('background grading failed attempt=%s', attempt_id)
        finally:
            connections.close_all()

    threading.Thread(target=_run, daemon=True).start()