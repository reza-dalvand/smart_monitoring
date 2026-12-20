"""پنل بررسی/تأیید تصحیح تشریحی معلم (مرحله ۵)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from question_bank.constants import QuestionType
from .ai_grading import AIGradingService, recompute_attempt, trigger_grading_async
from .audit import TeacherAuditService
from .constants import TeacherPermission, AnswerGradingStatus, GradeSource
from .decorators import teacher_scope_required, teacher_permission_required
from .models import AssessmentAnswer, AssessmentAnswerGradeLog, AssessmentAttempt


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
def review_list(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempts = assessment.attempts.select_related('student').order_by('-submitted_at', '-started_at')
    return render(request, 'teacher/assessments/review_list.html', {
        'assessment': assessment, 'attempts': attempts,
        'title': 'بررسی تصحیح: ' + assessment.title,
    })


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
def review_attempt(request, assessment_id, attempt_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempt = get_object_or_404(assessment.attempts, id=attempt_id)
    essays = (attempt.answers.select_related('assessment_question__bank_question')
              .filter(assessment_question__bank_question__question_type=QuestionType.ESSAY)
              .order_by('assessment_question__order'))
    items = []
    for ans in essays:
        bq = ans.assessment_question.bank_question
        items.append({
            'answer': ans, 'question': bq,
            'rubrics': bq.rubrics.all(),
            'logs': ans.grade_logs.all()[:10],
            'max_score': ans.assessment_question.score,
        })
    return render(request, 'teacher/assessments/review_attempt.html', {
        'assessment': assessment, 'attempt': attempt, 'items': items,
        'title': 'تصحیح تشریحی: ' + attempt.full_name,
    })


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
@require_POST
def review_grade_attempt(request, assessment_id, attempt_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempt = get_object_or_404(assessment.attempts, id=attempt_id)
    AIGradingService().grade_attempt(attempt.id)
    messages.success(request, 'تصحیح هوش مصنوعی انجام شد.')
    return redirect('teacher:assessment_review_attempt', assessment_id=assessment.id, attempt_id=attempt.id)


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
@require_POST
def review_grade_all(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    for attempt in assessment.attempts.all():
        trigger_grading_async(attempt.id)
    messages.success(request, 'تصحیح در پس‌زمینه شروع شد؛ صفحه را چند لحظه بعد تازه کنید.')
    return redirect('teacher:assessment_review', assessment_id=assessment.id)


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
@require_POST
def review_confirm(request, assessment_id, attempt_id, answer_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempt = get_object_or_404(assessment.attempts, id=attempt_id)
    answer = get_object_or_404(attempt.answers, id=answer_id)
    max_score = answer.assessment_question.score
    try:
        score = float(request.POST.get('teacher_score', ''))
    except (TypeError, ValueError):
        messages.error(request, 'نمره واردشده نامعتبر است.')
        return redirect('teacher:assessment_review_attempt', assessment_id=assessment.id, attempt_id=attempt.id)
    score = max(0.0, min(score, max_score))
    old = answer.teacher_score if answer.teacher_score is not None else answer.ai_score
    answer.teacher_score = score
    answer.teacher_feedback = request.POST.get('teacher_feedback', '')
    answer.graded_by = request.user
    answer.graded_at = timezone.now()
    answer.grading_status = AnswerGradingStatus.COMPLETED
    answer.needs_teacher_review = False
    answer.save(update_fields=['teacher_score', 'teacher_feedback', 'graded_by', 'graded_at',
                               'grading_status', 'needs_teacher_review', 'updated_at'])
    AssessmentAnswerGradeLog.objects.create(
        answer=answer, source=GradeSource.TEACHER, old_score=old, new_score=score,
        changed_by=request.user, note=answer.teacher_feedback or 'تأیید/اصلاح معلم')
    recompute_attempt(attempt)
    TeacherAuditService.log(request, action='assessment_grade', object_type='AssessmentAnswer',
                            object_id=answer.id, classroom=assessment.classroom)
    messages.success(request, 'نمره نهایی ثبت شد.')
    return redirect('teacher:assessment_review_attempt', assessment_id=assessment.id, attempt_id=attempt.id)