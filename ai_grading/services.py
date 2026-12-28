from decimal import Decimal

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from ai_grading.models import AIGradingJob
from ai_grading.prompts import build_messages
from ai_grading.providers import get_provider
from ai_grading.validators import AIValidationError, validate_grading_result
from examinations.models import Question, StudentAnswer
from examinations.services import recompute_scores
from grading.models import GradingHistory


def _config():
    return settings.AI_ESSAY_GRADING


def enqueue_for_answer(answer, *, reset=False):
    if answer.question.kind != Question.Kind.ESSAY:
        return None                                   # هرگز MCQ به AI نمی‌رود
    job, created = AIGradingJob.objects.get_or_create(
        answer=answer,
        defaults={"provider": get_provider().name,
                  "model_name": _config().get("MODEL", ""),
                  "max_attempts": _config().get("MAX_GRADING_ATTEMPTS", 3)})
    if reset and not created:
        job.status = AIGradingJob.Status.PENDING
        job.attempts = 0
        job.error = ""
        job.save(update_fields=["status", "attempts", "error", "updated_at"])
    return job


def enqueue_for_attempt(attempt):
    for answer in attempt.answers.select_related("question"):
        if answer.question.kind != Question.Kind.ESSAY:
            continue
        has_content = bool(answer.text.strip()) or answer.files.exists()
        if not has_content:
            if answer.final_score is None:            # پاسخ خالی → صفر بدون AI
                answer.final_score = Decimal("0")
                answer.feedback = "پاسخی ثبت نشده بود."
                answer.save(update_fields=["final_score", "feedback"])
            continue
        enqueue_for_answer(answer)
    recompute_scores(attempt)


def rate_limited():
    limits = settings.AI_RATE_LIMIT
    now = timezone.now()
    per_min = AIGradingJob.objects.filter(started_at__gte=now - timezone.timedelta(minutes=1)).count()
    per_hour = AIGradingJob.objects.filter(started_at__gte=now - timezone.timedelta(hours=1)).count()
    return per_min >= limits["REQUESTS_PER_MINUTE"] or per_hour >= limits["REQUESTS_PER_HOUR"]


def claim_next_job():
    """Claim اتمیک سازگار با SQLite: فقط یک worker برنده می‌شود."""
    now = timezone.now()
    with transaction.atomic():
        job = AIGradingJob.objects.filter(status=AIGradingJob.Status.PENDING).order_by("created_at").first()
        if job is None:
            return None
        won = AIGradingJob.objects.filter(pk=job.pk, status=AIGradingJob.Status.PENDING).update(
            status=AIGradingJob.Status.RUNNING, started_at=now, attempts=F("attempts") + 1)
        if not won:
            return None
        return AIGradingJob.objects.select_related("answer__question", "answer__attempt").get(pk=job.pk)


def _fail(job, error, raw=""):
    job.error = str(error)[:2000]
    job.raw_response = (raw or "")[:4000]
    job.finished_at = timezone.now()
    if job.attempts < job.max_attempts:
        job.status = AIGradingJob.Status.PENDING      # تلاش مجدد در poll بعدی
    else:
        job.status = AIGradingJob.Status.FAILED
    job.save()


def _apply(job, result):
    answer = job.answer
    score = Decimal(str(result["score"]))
    answer.ai_score = score
    auto_apply = _config().get("AUTO_APPLY", True)
    if auto_apply:
        old = answer.final_score
        answer.final_score = score
        answer.feedback = result["feedback"]
        answer.graded_at = timezone.now()
        answer.save(update_fields=["ai_score", "final_score", "feedback", "graded_at"])
        GradingHistory.objects.create(
            actor=None, content_type=ContentType.objects.get_for_model(answer),
            object_id=answer.pk, field="final_score", old_score=old, new_score=score,
            reason="ai_suggestion")
        recompute_scores(answer.attempt)
    else:
        answer.save(update_fields=["ai_score"])


def process_job(job):
    answer = job.answer
    system, user = build_messages(answer=answer, max_score=answer.question.score)
    raw = ""
    try:
        raw = get_provider().grade(system=system, user=user, max_score=answer.question.score)
        result = validate_grading_result(raw, max_score=answer.question.score)
    except AIValidationError as e:
        _fail(job, e, raw)
        return
    except Exception as e:                            # خطای شبکه/timeout/provider
        _fail(job, e, raw)
        return
    job.status = AIGradingJob.Status.SUCCEEDED
    job.result = result
    job.raw_response = raw[:4000]
    job.error = ""
    job.finished_at = timezone.now()
    job.save()
    _apply(job, result)


def process_pending():
    """یک دور پردازش؛ توسط worker و تست‌ها استفاده می‌شود."""
    processed = 0
    while not rate_limited():
        job = claim_next_job()
        if job is None:
            break
        process_job(job)
        processed += 1
    return processed