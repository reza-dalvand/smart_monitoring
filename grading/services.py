from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.utils import timezone

from grading.models import Grade, GradingHistory


class GradingError(Exception):
    pass


def _history(actor, target, old, new, reason, field="score"):
    GradingHistory.objects.create(
        actor=actor, content_type=ContentType.objects.get_for_model(target),
        object_id=target.pk, field=field, old_score=old, new_score=new, reason=reason)


# ───────── تکلیف (فاز ۳) ─────────

def record_grade(*, actor, submission, score, feedback=""):
    assignment = submission.assignment
    if assignment.classroom.teacher_id != actor.id:
        raise GradingError("فقط معلم کلاس می‌تواند نمره ثبت کند.")
    score = Decimal(str(score))
    if score < 0 or score > assignment.total_score:
        raise GradingError(f"نمره باید بین ۰ و {assignment.total_score} باشد.")
    grade = getattr(submission, "grade", None)
    old = grade.score if grade else None
    if grade is None:
        grade = Grade(submission=submission)
    grade.score = score
    grade.feedback = feedback
    grade.graded_by = actor
    grade.graded_at = timezone.now()
    grade.save()
    _history(actor, submission, old, score, "manual")
    return grade


def clear_grade(*, actor, submission, reason="resubmission"):
    grade = getattr(submission, "grade", None)
    if grade is None:
        return
    old = grade.score
    grade.delete()
    _history(actor, submission, old, None, reason)


# ───────── تشریحی آزمون (فاز ۵) ─────────

def record_answer_grade(*, actor, answer, score, feedback=""):
    from examinations.services import recompute_scores
    exam = answer.question.examination
    if exam.classroom.teacher_id != actor.id:
        raise GradingError("فقط معلم کلاس می‌تواند نمره ثبت کند.")
    if answer.question.kind != "essay":
        raise GradingError("تصحیح دستی فقط برای سؤال تشریحی است.")
    score = Decimal(str(score))
    if score < 0 or score > answer.question.score:
        raise GradingError(f"نمره باید بین ۰ و {answer.question.score} باشد.")
    old = answer.final_score
    answer.final_score = score
    answer.feedback = feedback
    answer.graded_by = actor
    answer.graded_at = timezone.now()
    answer.save(update_fields=["final_score", "feedback", "graded_by", "graded_at"])
    _history(actor, answer, old, score, "manual", field="final_score")
    recompute_scores(answer.attempt)
    return answer