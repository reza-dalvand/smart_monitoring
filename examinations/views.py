from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from classrooms.models import ClassroomMembership
from classrooms.services import get_current_membership
from common.access import student_required, teacher_required
from examinations import services
from examinations.models import Examination, ExamAttempt, Question
from decimal import Decimal
from django.contrib.contenttypes.models import ContentType
from django.db.models import Avg, Max, Min
from grading import services as grading_services
from grading.models import GradingHistory
from ai_grading import services as ai_services
from ai_grading.models import AIGradingJob
from examinations.models import StudentAnswer
from examinations.forms import ExaminationForm, QuestionForm, EssayGradeForm

def _my_exam(user, pk):
    return get_object_or_404(Examination, pk=pk, classroom__teacher=user)


# ───────── معلم: ساخت آزمون ─────────

@teacher_required
def exam_list(request):
    qs = services.teacher_exams(request.user)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "examinations/list.html", {"page": page, "q": q})


@teacher_required
def exam_create(request):
    form = ExaminationForm(request.POST or None, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data); classroom = data.pop("classroom")
        services.create_exam(teacher=request.user, classroom=classroom, data=data)
        messages.success(request, "آزمون ایجاد شد.")
        return redirect("exams:list")
    return render(request, "examinations/form.html", {"form": form, "title": "ایجاد آزمون"})


@teacher_required
def exam_edit(request, pk):
    exam = _my_exam(request.user, pk)
    form = ExaminationForm(request.POST or None, instance=exam, teacher=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data); data.pop("classroom", None)
        services.update_exam(exam=exam, data=data)
        messages.success(request, "آزمون به‌روزرسانی شد.")
        return redirect("exams:detail", pk=exam.pk)
    return render(request, "examinations/form.html", {"form": form, "title": "ویرایش آزمون", "exam": exam})


@teacher_required
def exam_detail(request, pk):
    exam = _my_exam(request.user, pk)
    return render(request, "examinations/detail.html",
                  {"exam": exam, "questions": exam.questions.all(),
                   "attempts_count": exam.attempts.count()})


@teacher_required
@require_POST
def exam_publish(request, pk):
    exam = _my_exam(request.user, pk)
    services.set_exam_published(exam=exam, published=not exam.is_published)
    messages.success(request, "وضعیت انتشار تغییر کرد.")
    return redirect("exams:list")


@teacher_required
def exam_delete(request, pk):
    exam = _my_exam(request.user, pk)
    has_attempts = exam.attempts.exists()
    if request.method == "POST":
        result = services.delete_exam(exam=exam)
        messages.success(request, "آزمون حذف شد." if result == "deleted"
                         else "آزمون دارای تلاش است؛ به‌جای حذف، از انتشار خارج شد.")
        return redirect("exams:list")
    return render(request, "examinations/confirm_delete.html", {"exam": exam, "has_attempts": has_attempts})


@teacher_required
def question_create(request, pk):
    exam = _my_exam(request.user, pk)
    form = QuestionForm(request.POST or None, request.FILES or None, exam=exam,
                        initial={"order": exam.questions.count() + 1})
    if request.method == "POST" and form.is_valid():
        services.save_question(exam=exam, data=form.model_data(), options=form.options)
        messages.success(request, "سؤال ثبت شد.")
        return redirect("exams:detail", pk=exam.pk)
    return render(request, "examinations/question_form.html", {"form": form, "exam": exam, "title": "افزودن سؤال"})


@teacher_required
def question_edit(request, pk, qid):
    exam = _my_exam(request.user, pk)
    question = get_object_or_404(Question, pk=qid, examination=exam)
    form = QuestionForm(request.POST or None, request.FILES or None, instance=question, exam=exam)
    if request.method == "POST" and form.is_valid():
        services.save_question(exam=exam, data=form.model_data(), options=form.options, instance=question)
        messages.success(request, "سؤال به‌روزرسانی شد.")
        return redirect("exams:detail", pk=exam.pk)
    return render(request, "examinations/question_form.html",
                  {"form": form, "exam": exam, "title": "ویرایش سؤال", "question": question})


@teacher_required
@require_POST
def question_delete(request, pk, qid):
    exam = _my_exam(request.user, pk)
    question = get_object_or_404(Question, pk=qid, examination=exam)
    try:
        services.delete_question(question=question)
        messages.success(request, "سؤال حذف شد.")
    except services.ExamError as e:
        messages.error(request, str(e))
    return redirect("exams:detail", pk=exam.pk)


# ───────── دانش‌آموز ─────────

@student_required
def student_exam_list(request):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    now = timezone.now()
    exams = (Examination.objects.filter(classroom=membership.classroom, is_published=True)
             .order_by("-starts_at"))
    items = []
    for e in exams:
        used = ExamAttempt.objects.filter(examination=e, student=request.user).count()
        last = ExamAttempt.objects.filter(examination=e, student=request.user).order_by("-number").first()
        status = "upcoming" if now < e.starts_at else ("active" if now <= e.ends_at else "closed")
        items.append({"exam": e, "used": used, "last": last, "status": status})
    return render(request, "examinations/student_list.html", {"items": items, "membership": membership})


@student_required
def student_exam_detail(request, pk):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    exam = get_object_or_404(Examination, pk=pk, classroom=membership.classroom, is_published=True)
    now = timezone.now()
    attempts = ExamAttempt.objects.filter(examination=exam, student=request.user).order_by("-number")
    active = services.get_active_attempt(request.user, exam)
    can_start = (exam.starts_at <= now <= exam.ends_at and attempts.count() < exam.max_attempts)
    return render(request, "examinations/student_detail.html",
                  {"exam": exam, "attempts": attempts, "active": active, "can_start": can_start, "now": now})


@student_required
@require_POST
def attempt_start(request, pk):
    membership = get_current_membership(request.user)
    if membership is None:
        return redirect("onboarding:teachers")
    exam = get_object_or_404(Examination, pk=pk, classroom=membership.classroom, is_published=True)
    try:
        attempt = services.start_attempt(student=request.user, exam=exam)
        return redirect("my_exams:player", attempt_id=attempt.pk)
    except services.ExamError as e:
        messages.error(request, str(e))
        return redirect("my_exams:detail", pk=exam.pk)


@student_required
def player(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, pk=attempt_id, student=request.user)
    try:
        services.ensure_active(attempt)
    except services.AttemptNotActiveError:
        return redirect("my_exams:result", attempt_id=attempt.pk)
    questions = services.ordered_questions(attempt)
    if not questions:
        messages.error(request, "این آزمون سؤالی ندارد.")
        return redirect("my_exams:detail", pk=attempt.examination.pk)
    index = max(0, min(int(request.GET.get("q", 0)), len(questions) - 1))
    question = questions[index]
    answer = attempt.answers.get(question=question)
    remaining = max(0, int((attempt.expires_at - timezone.now()).total_seconds()))
    return render(request, "examinations/player.html",
                  {"attempt": attempt, "exam": attempt.examination, "questions": questions,
                   "index": index, "question": question, "answer": answer, "remaining": remaining,
                   "total": len(questions)})


@student_required
def result(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt.objects.select_related("examination"),
                                pk=attempt_id, student=request.user)
    visible = services.results_visible(attempt)
    rows = []
    if visible:
        for a in attempt.answers.select_related("question", "selected_option").all():
            correct_text = None
            if a.question.kind == Question.Kind.MCQ and attempt.examination.show_correct_answers:
                co = a.question.options.filter(is_correct=True).first()
                correct_text = co.text if co else None
            rows.append({"answer": a, "correct_text": correct_text})
    return render(request, "examinations/result.html",
                  {"attempt": attempt, "exam": attempt.examination, "visible": visible, "rows": rows})


# ───────── API خصوصی Player ─────────

def _attempt(user, attempt_id):
    return get_object_or_404(ExamAttempt, pk=attempt_id, student=user)


def _question(attempt, qid):
    return get_object_or_404(Question, pk=qid, examination=attempt.examination)


@student_required
@require_GET
def api_option(request, attempt_id, qid, n):
    attempt = _attempt(request.user, attempt_id)
    question = _question(attempt, qid)
    try:
        return JsonResponse({"ok": True, **services.option_payload(attempt=attempt, question=question, n=n)})
    except services.AttemptNotActiveError:
        return JsonResponse({"ok": False, "expired": True,
                             "redirect": reverse("my_exams:result", args=[attempt.pk])}, status=409)
    except services.ExamError as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)


@student_required
@require_POST
def api_save(request, attempt_id, qid):
    attempt = _attempt(request.user, attempt_id)
    question = _question(attempt, qid)
    try:
        if question.kind == Question.Kind.MCQ:
            services.save_answer(attempt=attempt, question=question,
                                 selected_option=int(request.POST.get("selected_option", 0)))
        else:
            services.save_answer(attempt=attempt, question=question,
                                 text=request.POST.get("text"), file=request.FILES.get("file"))
        return JsonResponse({"ok": True})
    except services.AttemptNotActiveError:
        return JsonResponse({"ok": False, "expired": True,
                             "redirect": reverse("my_exams:result", args=[attempt.pk])}, status=409)
    except (services.ExamError, ValueError) as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)


@student_required
@require_POST
def api_submit(request, attempt_id):
    attempt = _attempt(request.user, attempt_id)
    services.finalize_attempt(attempt)
    return JsonResponse({"ok": True, "redirect": reverse("my_exams:result", args=[attempt.pk])})


@login_required
@require_GET
def question_image(request, qid):
    question = get_object_or_404(Question.objects.select_related("examination__classroom"), pk=qid)
    exam = question.examination
    u = request.user
    is_teacher = exam.classroom.teacher_id == u.id
    is_member = ClassroomMembership.objects.filter(classroom=exam.classroom, student=u, status="active").exists()
    if not (is_teacher or is_member):
        raise PermissionDenied
    if not question.image:
        raise PermissionDenied
    resp = FileResponse(question.image.open("rb"), content_type="image/png")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp





@teacher_required
def exam_report(request, pk):
    exam = _my_exam(request.user, pk)
    total_students = ClassroomMembership.objects.filter(classroom=exam.classroom, status="active").count()
    attempts = list(exam.attempts.filter(status__in=["submitted", "expired"]).select_related("student"))
    latest = {}
    for a in attempts:
        latest[a.student_id] = a                     # آخرین تلاش هر دانش‌آموز
    scores = [a.total_score for a in latest.values() if a.total_score is not None]
    stats = {
        "total_students": total_students,
        "participants": len(latest),
        "absentees": total_students - len(latest),
        "avg": round(sum(scores) / len(scores), 2) if scores else None,
        "max": max(scores) if scores else None,
        "min": min(scores) if scores else None,
    }
    buckets = [0] * 5
    for s in scores:
        pct = float(s) / float(exam.total_score) * 100 if exam.total_score else 0
        buckets[min(4, int(pct // 20))] += 1
    distribution = [{"label": f"{i*20}–{(i+1)*20}%", "count": c} for i, c in enumerate(buckets)]
    max_bucket = max(buckets) or 1
    for d in distribution:
        d["pct"] = int(d["count"] / max_bucket * 100)

    mcq_stats = []
    for q in exam.questions.filter(kind="mcq"):
        answers = StudentAnswer.objects.filter(question=q, attempt__in=attempts)
        total = answers.count()
        correct = answers.filter(is_correct=True).count()
        mcq_stats.append({"question": q, "total": total,
                          "pct": round(correct / total * 100, 1) if total else 0})
    essay_answers = StudentAnswer.objects.filter(question__examination=exam, question__kind="essay")
    essay_status = {
        "total": essay_answers.count(),
        "graded": essay_answers.filter(final_score__isnull=False).count(),
        "pending_jobs": AIGradingJob.objects.filter(answer__question__examination=exam,
                                                    status__in=["pending", "running"]).count(),
        "failed_jobs": AIGradingJob.objects.filter(answer__question__examination=exam, status="failed").count(),
    }
    return render(request, "examinations/report.html",
                  {"exam": exam, "stats": stats, "distribution": distribution,
                   "mcq_stats": mcq_stats, "essay_status": essay_status,
                   "attempts": sorted(latest.values(), key=lambda a: a.student.last_name)})


@teacher_required
def attempt_review(request, pk, attempt_id):
    exam = _my_exam(request.user, pk)
    attempt = get_object_or_404(ExamAttempt.objects.select_related("student"),
                                pk=attempt_id, examination=exam)
    ct = ContentType.objects.get_for_model(StudentAnswer)
    rows = []
    for a in attempt.answers.select_related("question", "selected_option").prefetch_related("files"):
        job = getattr(a, "ai_job", None)
        history = GradingHistory.objects.filter(content_type=ct, object_id=a.pk)
        form = EssayGradeForm(initial={"score": a.final_score, "feedback": a.feedback}) if a.question.kind == "essay" else None
        rows.append({"answer": a, "job": job, "history": history, "form": form})
    return render(request, "examinations/attempt_review.html",
                  {"exam": exam, "attempt": attempt, "rows": rows})


@teacher_required
@require_POST
def answer_grade(request, pk, answer_id):
    exam = _my_exam(request.user, pk)
    answer = get_object_or_404(StudentAnswer, pk=answer_id, question__examination=exam)
    form = EssayGradeForm(request.POST)
    if form.is_valid():
        try:
            grading_services.record_answer_grade(
                actor=request.user, answer=answer,
                score=form.cleaned_data["score"], feedback=form.cleaned_data["feedback"])
            messages.success(request, "نمره ثبت/اصلاح شد.")
        except grading_services.GradingError as e:
            messages.error(request, str(e))
    return redirect("exams:attempt_review", pk=exam.pk, attempt_id=answer.attempt_id)


@teacher_required
@require_POST
def answer_ai_retry(request, pk, answer_id):
    exam = _my_exam(request.user, pk)
    answer = get_object_or_404(StudentAnswer, pk=answer_id, question__examination=exam)
    ai_services.enqueue_for_answer(answer, reset=True)
    messages.success(request, "درخواست تصحیح هوشمند در صف قرار گرفت.")
    return redirect("exams:attempt_review", pk=exam.pk, attempt_id=answer.attempt_id)