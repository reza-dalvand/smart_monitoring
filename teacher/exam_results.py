"""پنل نتایج آزمون هوشمند معلم (مرحله ۶): جدول، آمار، جزئیات، نظارت، خروجی Excel."""
from xml.sax.saxutils import escape

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .audit import TeacherAuditService
from .constants import TeacherPermission, ExamAttemptStatus
from question_bank.constants import QuestionType
from .decorators import teacher_scope_required, teacher_permission_required
from .models import AssessmentAttempt, AssessmentAnswer, AssessmentMonitoringEvent


SUBMITTED = (ExamAttemptStatus.SUBMITTED, ExamAttemptStatus.AUTO_SUBMITTED)


def _essay_score(a):
    if a.final_score is not None and a.auto_score is not None:
        return round(a.final_score - a.auto_score, 2)
    return a.ai_score


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
def results(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempts = list(assessment.attempts.prefetch_related('answers')
                    .order_by('-submitted_at', '-started_at'))

    submitted = [a for a in attempts if a.status in SUBMITTED]
    scores = [a.final_score for a in submitted if a.final_score is not None]
    stats = {
        'participants': len(submitted),
        'avg': round(sum(scores) / len(scores), 2) if scores else 0,
        'max': max(scores) if scores else 0,
        'min': min(scores) if scores else 0,
        'total_exits': sum(a.exit_count for a in submitted),
    }

    aqs = list(assessment.questions.select_related(
        'bank_question__module__book', 'question').order_by('order'))
    qstat = {aq.id: {'total': 0, 'correct': 0, 'aq': aq} for aq in aqs}
    mod = {}
    for aq in aqs:
        # فقط سوالاتی که پودمان دارند در آمار پودمانی جمع می‌شوند (آزمون مهمان = بدون پودمان).
        if aq.bank_question_id and aq.bank_question.module_id:
            m = aq.bank_question.module
            mod.setdefault(m.id, {'title': str(m), 'earned': 0.0, 'max': 0.0})
            mod[m.id]['max'] += aq.score
    for a in attempts:
        for ans in a.answers.all():
            s = qstat.get(ans.assessment_question_id)
            if s:
                s['total'] += 1
                if ans.is_correct:
                    s['correct'] += 1
            aq = ans.assessment_question
            if aq.bank_question_id and aq.bank_question.module_id and ans.auto_score is not None:
                m = aq.bank_question.module
                if m.id in mod:
                    mod[m.id]['earned'] += ans.auto_score

    questions = []
    for aq in aqs:
        s = qstat[aq.id]
        rate = round(100 * s['correct'] / s['total'], 1) if s['total'] else None
        questions.append({'aq': aq, 'total': s['total'], 'correct': s['correct'], 'rate': rate})
    hard = sorted([q for q in questions if q['rate'] is not None and q['aq'].question_type == QuestionType.MCQ],
                  key=lambda x: x['rate'])[:5]
    modules = [{'title': v['title'], 'rate': round(100 * v['earned'] / v['max'], 1) if v['max'] else 0}
               for v in mod.values()]

    rows = []
    for a in attempts:
        rows.append({'attempt': a, 'answered': len(a.answers.all()),
                     'mcq': a.auto_score, 'essay': _essay_score(a)})

    return render(request, 'teacher/assessments/results.html', {
        'assessment': assessment, 'stats': stats, 'rows': rows,
        'questions': questions, 'hard': hard, 'modules': modules,
        'title': 'نتایج آزمون: ' + assessment.title,
    })


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
def result_detail(request, assessment_id, attempt_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempt = get_object_or_404(assessment.attempts, id=attempt_id)
    answers = (attempt.answers.select_related(
        'assessment_question__bank_question__module', 'selected_option', 'graded_by')
        .order_by('assessment_question__order'))
    events = attempt.monitoring_events.order_by('received_at')[:100]
    return render(request, 'teacher/assessments/result_detail.html', {
        'assessment': assessment, 'attempt': attempt, 'answers': answers,
        'events': events, 'title': 'جزئیات نتایج: ' + attempt.full_name,
    })


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
@require_POST
def result_note(request, assessment_id, attempt_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempt = get_object_or_404(assessment.attempts, id=attempt_id)
    attempt.teacher_note = request.POST.get('teacher_note', '')
    attempt.save(update_fields=['teacher_note', 'updated_at'])
    TeacherAuditService.log(request, action='assessment_note', object_type='AssessmentAttempt',
                            object_id=attempt.id, classroom=assessment.classroom)
    messages.success(request, 'یادداشت ذخیره شد.')
    return redirect('teacher:result_detail', assessment_id=assessment.id, attempt_id=attempt.id)


# ──────────────────────────────────────────────────────────
#  خروجی Excel (بدون وابستگی جدید — فرمت XML 2003 که در Excel باز می‌شود)
# ──────────────────────────────────────────────────────────
def _cell(v):
    if isinstance(v, (int, float)):
        return f'<Cell><Data ss:Type="Number">{v}</Data></Cell>'
    return f'<Cell><Data ss:Type="String">{escape(str(v))}</Data></Cell>'


def _excel_xml(sheet, header, rows):
    head = '<Row>' + ''.join(_cell(h) for h in header) + '</Row>'
    body = ''.join('<Row>' + ''.join(_cell(c) for c in r) + '</Row>' for r in rows)
    return (
        '<?xml version="1.0"?>\n'
        '<?mso-application progid="Excel.Sheet"?>\n'
        '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" '
        'xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">\n'
        f'<Worksheet ss:Name="{escape(sheet)}"><Table>{head}{body}</Table></Worksheet>\n'
        '</Workbook>'
    )


@teacher_scope_required
@teacher_permission_required(TeacherPermission.ASSESSMENT_GRADE)
def results_export_excel(request, assessment_id):
    scope = request.teacher_scope
    assessment = scope.get_assessment_or_404(assessment_id)
    attempts = assessment.attempts.prefetch_related('answers').order_by('-submitted_at', '-started_at')
    header = ['نام', 'نام خانوادگی', 'کلاس', 'زمان شروع', 'زمان ارسال',
              'تعداد پاسخ', 'نمره چهارگزینه‌ای', 'نمره تشریحی', 'نمره کل',
              'تعداد خروج', 'مجموع مدت خروج(ثانیه)', 'وضعیت تصحیح', 'علامت‌گذاری']
    rows = []
    for a in attempts:
        rows.append([
            a.first_name, a.last_name, a.class_name or '',
            a.started_at.strftime('%Y-%m-%d %H:%M') if a.started_at else '',
            a.submitted_at.strftime('%Y-%m-%d %H:%M') if a.submitted_at else '',
            len(a.answers.all()),
            a.auto_score if a.auto_score is not None else '',
            _essay_score(a) if _essay_score(a) is not None else '',
            a.final_score if a.final_score is not None else '',
            a.exit_count, round(a.total_exit_seconds, 1),
            a.get_grading_status_display(),
            'بله' if a.flagged else 'خیر',
        ])
    content = _excel_xml('نتایج', header, rows)
    resp = HttpResponse(content, content_type='application/vnd.ms-excel; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="results_{assessment.id}.xls"'
    return resp