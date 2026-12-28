import random
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from attendance.services import gate_passed
from classrooms.services import get_current_membership
from common.validators import validate_document
from examinations.models import (Examination, Question, QuestionOption, ExamAttempt,
                                 StudentAnswer, StudentAnswerFile)


class ExamError(Exception):
    pass

class ExamUnavailableError(ExamError):
    pass

class NotClassMemberError(ExamError):
    pass

class AttendanceRequiredError(ExamError):
    pass

class AttemptsExhaustedError(ExamError):
    pass

class AttemptNotActiveError(ExamError):
    pass


# ───────── ساخت آزمون (معلم) ─────────

def teacher_exams(teacher):
    return (Examination.objects.filter(classroom__teacher=teacher).select_related("classroom")
            .annotate(questions_count=Count("questions", distinct=True),
                      attempts_count=Count("attempts", distinct=True)).order_by("-starts_at"))


def create_exam(*, teacher, classroom, data):
    if classroom.teacher_id != teacher.id:
        raise ExamError("دسترسی به این کلاس مجاز نیست.")
    return Examination.objects.create(classroom=classroom, created_by=teacher, **data)


def update_exam(*, exam, data):
    for k, v in data.items():
        setattr(exam, k, v)
    exam.save()
    return exam


def set_exam_published(*, exam, published):
    exam.is_published = published
    exam.save(update_fields=["is_published"])


def delete_exam(*, exam):
    if exam.attempts.exists():
        exam.is_published = False
        exam.save(update_fields=["is_published"])
        return "unpublished"
    exam.delete()
    return "deleted"


@transaction.atomic
def save_question(*, exam, data, options=None, instance=None):
    q = instance if instance is not None else Question(examination=exam)
    for k, v in data.items():
        setattr(q, k, v)
    q.save()
    if q.kind == Question.Kind.MCQ:
        correct = int(options["correct"])
        for n in range(1, 5):                      # اول همه را غیرصحیح کن (ضد تداخل unique جزئی)
            opt, _ = QuestionOption.objects.get_or_create(question=q, order=n)
            opt.text = options[n]
            opt.is_correct = False
            opt.save()
        opt = QuestionOption.objects.get(question=q, order=correct)
        opt.is_correct = True
        opt.save()
    else:
        q.options.all().delete()
    return q


def delete_question(*, question):
    if question.answers.exists():
        raise ExamError("این سؤال پاسخ دارد و حذف نمی‌شود.")
    question.delete()


# ───────── چرخهٔ تلاش (دانش‌آموز) ─────────

def ordered_questions(attempt):
    qs = list(attempt.examination.questions.all())
    if attempt.examination.shuffle_questions:
        random.Random(attempt.pk).shuffle(qs)      # قطعی؛ بدون نیاز به فیلد ذخیره‌سازی
    return qs


def get_active_attempt(student, exam):
    return ExamAttempt.objects.filter(examination=exam, student=student, status="in_progress").first()


@transaction.atomic
def start_attempt(*, student, exam):
    membership = get_current_membership(student)
    if membership is None or membership.classroom_id != exam.classroom_id:
        raise NotClassMemberError("شما عضو این کلاس نیستید.")
    now = timezone.now()
    if not exam.is_published or not (exam.starts_at <= now <= exam.ends_at):
        raise ExamUnavailableError("آزمون در دسترس نیست.")
    if not gate_passed(student=student, activity=exam):
        raise AttendanceRequiredError("ابتدا حضور و غیاب را ثبت نهایی کنید.")
    existing = get_active_attempt(student, exam)
    if existing is not None:
        if now > existing.expires_at:
            finalize_attempt(existing, expired=True)
        else:
            return existing
    used = ExamAttempt.objects.filter(examination=exam, student=student).count()
    if used >= exam.max_attempts:
        raise AttemptsExhaustedError("تعداد دفعات مجاز شرکت تمام شد.")
    expires = min(now + timedelta(minutes=exam.duration_minutes), exam.ends_at)
    attempt = ExamAttempt.objects.create(examination=exam, student=student, number=used + 1,
                                         started_at=now, expires_at=expires, status="in_progress")
    for q in exam.questions.all():
        StudentAnswer.objects.create(attempt=attempt, question=q)
    return attempt


def ensure_active(attempt):
    if attempt.status != "in_progress":
        raise AttemptNotActiveError("تلاش فعال نیست.")
    if timezone.now() > attempt.expires_at:
        finalize_attempt(attempt, expired=True)
        raise AttemptNotActiveError("زمان آزمون پایان یافت.")


@transaction.atomic
def save_answer(*, attempt, question, selected_option=None, text=None, file=None):
    ensure_active(attempt)
    if question.examination_id != attempt.examination_id:
        raise ExamError("سؤال متعلق به این آزمون نیست.")
    answer = StudentAnswer.objects.get(attempt=attempt, question=question)
    if question.kind == Question.Kind.MCQ:
        opt = QuestionOption.objects.filter(question=question, order=selected_option).first()
        if opt is None:
            raise ExamError("گزینه نامعتبر است.")
        answer.selected_option = opt
        answer.save(update_fields=["selected_option"])
    else:
        if text is not None:
            if text.strip() and not question.allow_text:
                raise ExamError("ارسال متن برای این سؤال مجاز نیست.")
            answer.text = text
            answer.save(update_fields=["text"])
        if file is not None:
            if not question.allow_file:
                raise ExamError("ارسال فایل برای این سؤال مجاز نیست.")
            validate_document(file)
            StudentAnswerFile.objects.create(answer=answer, file=file,
                                             original_name=file.name, size=file.size)
    return answer


def option_payload(*, attempt, question, n):
    ensure_active(attempt)
    opt = QuestionOption.objects.filter(question=question, order=n).first()
    if opt is None:
        raise ExamError("گزینه یافت نشد.")
    return {"order": opt.order, "text": opt.text}   # هرگز is_correct اینجا نیست


def results_visible(attempt):
    exam = attempt.examination
    if attempt.status == "in_progress":
        return False
    if exam.results_policy == "immediate":
        return True
    if exam.results_policy == "after_close":
        return timezone.now() >= exam.ends_at
    return exam.results_published


@transaction.atomic
def finalize_attempt(attempt, *, expired=False):
    if attempt.status != "in_progress":
        return attempt
    now = timezone.now()
    mcq = Decimal("0")
    has_essay = False
    essay_sum = Decimal("0")
    essay_done = True
    for answer in attempt.answers.select_related("question", "selected_option"):
        if answer.question.kind == Question.Kind.MCQ:
            ok = bool(answer.selected_option and answer.selected_option.is_correct)
            answer.is_correct = ok
            answer.final_score = answer.question.score if ok else Decimal("0")
            answer.save(update_fields=["is_correct", "final_score"])
            mcq += answer.final_score
        else:
            has_essay = True
            if answer.final_score is None:
                essay_done = False
            else:
                essay_sum += answer.final_score
    attempt.mcq_score = mcq
    attempt.essay_score = essay_sum if (has_essay and essay_done) else (Decimal("0") if not has_essay else None)
    attempt.total_score = mcq + (attempt.essay_score or Decimal("0"))
    attempt.status = "expired" if expired else "submitted"
    attempt.submitted_at = now
    attempt.results_visible = results_visible(attempt)
    attempt.save()
    return attempt


def recompute_scores(attempt):
    """پس از تصحیح هر پاسخ، نمرات کل و وضعیت نمایش بازمحاسبه می‌شوند."""
    mcq = Decimal("0")
    essay_sum = Decimal("0")
    has_essay = False
    essay_done = True
    for a in attempt.answers.select_related("question"):
        if a.question.kind == Question.Kind.MCQ:
            mcq += a.final_score or Decimal("0")
        else:
            has_essay = True
            if a.final_score is None:
                essay_done = False
            else:
                essay_sum += a.final_score
    attempt.mcq_score = mcq
    attempt.essay_score = essay_sum if (has_essay and essay_done) else (Decimal("0") if not has_essay else None)
    attempt.total_score = mcq + (attempt.essay_score or Decimal("0"))
    attempt.results_visible = results_visible(attempt)
    attempt.save()
    return attempt


@transaction.atomic
def finalize_attempt(attempt, *, expired=False):
    if attempt.status != "in_progress":
        return attempt
    now = timezone.now()
    mcq = Decimal("0")
    for answer in attempt.answers.select_related("question", "selected_option"):
        if answer.question.kind == Question.Kind.MCQ:
            ok = bool(answer.selected_option and answer.selected_option.is_correct)
            answer.is_correct = ok
            answer.final_score = answer.question.score if ok else Decimal("0")
            answer.save(update_fields=["is_correct", "final_score"])
            mcq += answer.final_score
    attempt.mcq_score = mcq
    attempt.status = "expired" if expired else "submitted"
    attempt.submitted_at = now
    attempt.save()
    from ai_grading import services as ai_services      # lazy import (ضد circular)
    ai_services.enqueue_for_attempt(attempt)            # تشریحی‌ها → صف پایدار؛ کل بازمحاسبه می‌شود
    return attempt