"""ویوهای برگزاری آزمون عمومی (لینک) و دانش‌آموز واردشده."""
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import models
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.conf import settings
from teacher.ai_grading import trigger_grading_async
from teacher.constants import AssessmentStatus
from teacher.models import Assessment, AssessmentAttempt
from . import services
from .forms import GuestIdentityForm


def entry(request, token):
    assessment = services.get_assessment_by_token(token)
    if assessment is None:
        return render(request, 'exam/unavailable.html',
                      {'reason': 'لینک آزمون نامعتبر است.'}, status=404)
    if not assessment.is_available:
        return render(request, 'exam/unavailable.html',
                      {'reason': 'این آزمون در حال حاضر فعال نیست (وضعیت یا بازه زمانی).'}, status=403)
    if not assessment.allow_guest_access and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    if services.get_active_attempt(request, assessment):
        return redirect('exam:take', token=token)
    if services.count_attempts(request, assessment) >= assessment.max_attempts:
        return render(request, 'exam/unavailable.html',
                      {'reason': 'تعداد دفعات مجاز شرکت در این آزمون به پایان رسیده است.'}, status=403)
    # آزمون بدون کلاس: فیلد class_name را اختیاری در نظر می‌گیریم.
    class_name_initial = assessment.classroom.name if assessment.classroom else ''
    initial = {}
    if services._is_student(request.user):
        initial = {'first_name': request.user.first_name or request.user.username,
                   'last_name': request.user.last_name,
                   'class_name': class_name_initial}
    if request.method == 'POST':
        form = GuestIdentityForm(request.POST, initial=initial)
        if form.is_valid():
            fn = form.cleaned_data['first_name']
            ln = form.cleaned_data['last_name']
            cn = form.cleaned_data.get('class_name') or ''
            if (assessment.guest_require_class_match and assessment.classroom
                    and cn.strip() != assessment.classroom.name.strip()):
                form.add_error('class_name', 'نام کلاس با کلاس هدف آزمون مطابقت ندارد.')
            else:
                try:
                    services.start_attempt(request, assessment, fn, ln, cn)
                    return redirect('exam:take', token=token)
                except services.AttemptLimitReached:
                    form.add_error(None, 'تعداد دفعات مجاز شرکت به پایان رسیده است.')
    else:
        form = GuestIdentityForm(initial=initial)
    return render(request, 'exam/entry.html', {'assessment': assessment, 'form': form})


def take(request, token):
    assessment = services.get_assessment_by_token(token)
    if assessment is None:
        return redirect('exam:entry', token=token)
    attempt = services.get_active_attempt(request, assessment)
    if attempt is None:
        return redirect('exam:entry', token=token)
    if attempt.is_time_over:
        services.finalize_attempt(attempt, auto=True)
        return redirect('exam:submitted', token=token)
    questions = services.build_display_questions(services.ordered_questions(assessment, attempt))
    return render(request, 'exam/take.html', {
        'assessment': assessment, 'attempt': attempt, 'questions': questions,
        'saved': services.saved_answers_map(attempt),
        'remaining': attempt.remaining_seconds,
        'monitoring': assessment.monitoring_enabled,
        'watermark': f'{attempt.full_name} | تلاش {attempt.id} | {assessment.title}',
    })


@require_POST
def save(request, token):
    assessment = services.get_assessment_by_token(token)
    attempt = services.get_active_attempt(request, assessment) if assessment else None
    if attempt is None:
        return JsonResponse({'ok': False, 'error': 'no_attempt'}, status=403)
    if attempt.is_time_over:
        services.finalize_attempt(attempt, auto=True)
        return JsonResponse({'ok': True, 'submitted': True, 'remaining': 0})
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest('invalid json')
    answers = payload.get('answers', [])
    if not isinstance(answers, list):
        return HttpResponseBadRequest('invalid answers')
    n = services.save_answers(assessment, attempt, answers)
    return JsonResponse({'ok': True, 'saved': n, 'remaining': attempt.remaining_seconds})


@require_POST
def event(request, token):
    assessment = services.get_assessment_by_token(token)
    attempt = services.get_active_attempt(request, assessment) if assessment else None
    if attempt is None:
        return JsonResponse({'ok': False}, status=403)
    if not assessment.monitoring_enabled:
        return JsonResponse({'ok': True, 'ignored': True})
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest('invalid json')
    res = services.record_event(attempt, payload.get('type'), payload.get('uid'), payload.get('meta'))
    return JsonResponse({'ok': True, **res})


@require_POST
def submit(request, token):
    assessment = services.get_assessment_by_token(token)
    attempt = services.get_active_attempt(request, assessment) if assessment else None
    if attempt is None:
        return redirect('exam:entry', token=token)

    # اگر زمان تمام شده، پاسخ‌های جدید را ذخیره نکن؛ فقط تصحیح کن.
    if attempt.is_time_over:
        services.finalize_attempt(attempt, auto=True)
    else:
        answers = []
        for aq in assessment.questions.select_related('bank_question'):
            if aq.bank_question_id and aq.bank_question.question_type == 'essay':
                answers.append({'question': aq.id, 'text': request.POST.get(f't_{aq.id}', '')})
            elif aq.bank_question_id:
                answers.append({'question': aq.id, 'option': request.POST.get(f'q_{aq.id}')})
            else:
                answers.append({'question': aq.id, 'choice': request.POST.get(f'q_{aq.id}', '')})
        services.save_answers(assessment, attempt, answers)
        services.finalize_attempt(attempt, auto=False)

    if getattr(settings, 'AI_ESSAY_GRADING', {}).get('AUTO_GRADE_ON_SUBMIT', True):
        if attempt.answers.filter(grading_status='pending').exists():
            trigger_grading_async(attempt.id)
    return redirect('exam:submitted', token=token)


def submitted(request, token):
    assessment = services.get_assessment_by_token(token)
    if assessment is None:
        return render(request, 'exam/unavailable.html', {'reason': 'لینک نامعتبر است.'}, status=404)
    attempt = None
    if services._is_student(request.user):
        attempt = AssessmentAttempt.objects.filter(
            assessment=assessment, student=request.user).order_by('-submitted_at', '-started_at').first()
    if attempt is None:
        hist = request.session.get(services._key(assessment.id, 'history'), [])
        if hist:
            attempt = AssessmentAttempt.objects.filter(
                assessment=assessment, session_key__in=hist).order_by('-started_at').first()
    show_score = assessment.show_result and attempt and attempt.auto_score is not None
    # محاسبه نمره بخش تشریحی برای نمایش (بدون template filterهای پیچیده).
    essay_score = None
    if attempt and attempt.final_score is not None and attempt.auto_score is not None:
        try:
            essay_score = round(float(attempt.final_score) - float(attempt.auto_score), 2)
        except (TypeError, ValueError):
            essay_score = None
    return render(request, 'exam/submitted.html',
                  {'assessment': assessment, 'attempt': attempt,
                   'show_score': show_score, 'essay_score': essay_score})


@login_required
def my_exams(request):
    if getattr(request.user, 'role', None) != 'student':
        messages.error(request, 'این بخش مخصوص دانش‌آموزان است.')
        return redirect('dashboard:home')
    now = timezone.now()
    qs = (Assessment.objects.filter(
            classroom__students=request.user,
            status__in=[AssessmentStatus.PUBLISHED, AssessmentStatus.IN_PROGRESS])
          .filter(models.Q(start_time__isnull=True) | models.Q(start_time__lte=now),
                  models.Q(end_time__isnull=True) | models.Q(end_time__gte=now))
          .select_related('classroom', 'book').order_by('-created_at'))
    return render(request, 'exam/my_exams.html', {'assessments': qs})