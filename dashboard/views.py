from functools import wraps
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from django.conf import settings

from face.models import FaceProfile, FaceEmbedding
from .models import (
    Classroom, ClassSession, AttendanceCheck, AttendanceRecord,
    Question, StudentAnswer, WeeklySchedule, AIGenerationJob,
    AttendanceRequest, AttendanceRequestQuestion, AttendanceResponse,
)
from accounts.models import User, StudentProfile
from .forms import (
    ClassroomForm, WeeklyScheduleForm, CopyScheduleForm, AIGenerationForm,
    QuestionForm, AttendanceRequestForm, SelectQuestionsForm, StartSessionForm,
)
from .services import generate_questions_for_job, regenerate_rejected_question


def teacher_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        if request.user.role != 'teacher' and not request.user.is_superuser:
            messages.error(request, 'دسترسی فقط برای معلم مجاز است.')
            return redirect('dashboard:home')
        return view_func(request, *args, **kwargs)
    return wrapper


@login_required
def dashboard_home(request):
    """روتر بر اساس نقش کاربر (فقط معلم، دانش‌آموز و سوپریوزر)"""
    user = request.user

    if user.is_superuser:
        return redirect('/admin/') # یا یک داشبورد ساده مدیریتی

    role_redirects = {
        'student': 'dashboard:student_dashboard',
        'teacher': 'dashboard:teacher_dashboard',
    }

    redirect_name = role_redirects.get(user.role)
    if redirect_name:
        return redirect(redirect_name)

    messages.error(request, 'نقش کاربری معتبر نیست یا دسترسی ندارید.')
    return redirect('accounts:login')


# ========== داشبورد دانش‌آموز ==========
@login_required
def student_dashboard(request):
    student = request.user
    classrooms = student.enrolled_classes.all()

    total_sessions = ClassSession.objects.filter(classroom__students=student).count()
    total_attendance_checks = AttendanceCheck.objects.filter(session__classroom__students=student).count()

    present_count = AttendanceRecord.objects.filter(
        student=student, status='present', attendance_check__session__classroom__students=student
    ).count()
    absent_count = max(total_attendance_checks - present_count, 0)
    attendance_percentage = round((present_count / total_attendance_checks) * 100) if total_attendance_checks > 0 else 0

    # درخواست‌های فعال حضور و غیاب
    active_face_requests = AttendanceRequest.objects.filter(
        classroom__students=student, status='active', request_type__in=['face_only', 'face_and_question']
    ).filter(Q(face_deadline_at__isnull=True) | Q(face_deadline_at__gt=timezone.now())).select_related('classroom', 'session', 'teacher').order_by('-created_at')

    active_face_items = []
    for attendance_request in active_face_requests:
        response = AttendanceResponse.objects.filter(attendance_request=attendance_request, student=student).first()
        active_face_items.append({'request': attendance_request, 'response': response})

    # درخواست‌های فعال سوال
    active_question_requests = AttendanceRequest.objects.filter(
        classroom__students=student, status='active', request_type__in=['question_only', 'face_and_question']
    ).select_related('classroom', 'session', 'teacher').prefetch_related('request_questions__question').order_by('-created_at')

    active_question_items = []
    for attendance_request in active_question_requests:
        response = AttendanceResponse.objects.filter(attendance_request=attendance_request, student=student).first()
        face_verified = response and response.face_verified and response.final_status == 'present'
        can_answer = not attendance_request.requires_face or face_verified
        
        total_questions = attendance_request.request_questions.count()
        answered_count = StudentAnswer.objects.filter(attendance_request=attendance_request, student=student).count()

        active_question_items.append({
            'request': attendance_request, 'response': response, 'total_questions': total_questions,
            'answered_count': answered_count, 'can_answer': can_answer, 'all_answered': answered_count >= total_questions,
        })

    face_profile = FaceProfile.objects.filter(student=student).first()
    reference_images_count = FaceEmbedding.objects.filter(student_id=student.id, is_active=True).count()
    face_enrolled = reference_images_count >= settings.FACE_MIN_REFERENCE_IMAGES

    context = {
        'student': student, 'classrooms': classrooms,
        'attendance_percentage': attendance_percentage, 'present_count': present_count, 'absent_count': absent_count,
        'active_face_items': active_face_items, 'active_question_items': active_question_items,
        'face_enrolled': face_enrolled, 'reference_images_count': reference_images_count,
    }
    return render(request, 'dashboard/student_dashboard.html', context)


# ========== داشبورد معلم ==========
@login_required
def teacher_dashboard(request):
    return render(request, 'dashboard/teacher_dashboard.html', {'welcome_message': 'به داشبورد معلم خوش آمدید'})


def get_teacher_classrooms(user):
    return Classroom.objects.filter(teacher=user).order_by('name')


@teacher_required
def teacher_weekly_schedule(request):
    schedules = WeeklySchedule.objects.filter(classroom__teacher=request.user).select_related('classroom').order_by('day_of_week', 'start_time')
    # ... (منطق نمایش برنامه هفتگی معلم همانند قبل باقی می‌ماند)
    return render(request, 'dashboard/teacher/weekly_schedule.html', {'schedules': schedules})


@teacher_required
def teacher_active_classes(request):
    classrooms = get_teacher_classrooms(request.user).annotate(
        students_count=Count('students', distinct=True),
        active_requests=Count('attendance_requests', filter=Q(attendance_requests__status='active'), distinct=True)
    )
    return render(request, 'dashboard/teacher/active_classes.html', {'classrooms': classrooms})


@teacher_required
def teacher_class_detail(request, classroom_id):
    classroom = get_object_or_404(Classroom, id=classroom_id, teacher=request.user)
    sessions = classroom.sessions.order_by('-session_date')[:10]
    active_requests = classroom.attendance_requests.filter(status='active').order_by('-created_at')
    return render(request, 'dashboard/teacher/class_detail.html', {
        'classroom': classroom, 'sessions': sessions, 'active_requests': active_requests,
        'students_count': classroom.students.count()
    })


@teacher_required
def teacher_start_session(request, classroom_id):
    classroom = get_object_or_404(Classroom, id=classroom_id, teacher=request.user)
    if request.method == 'POST':
        form = StartSessionForm(request.POST)
        if form.is_valid():
            ClassSession.objects.create(classroom=classroom, topic=form.cleaned_data.get('topic', ''))
            messages.success(request, 'جلسه جدید با موفقیت شروع شد.')
            return redirect('dashboard:teacher_class_detail', classroom_id=classroom.id)
    return redirect('dashboard:teacher_class_detail', classroom_id=classroom.id)


@teacher_required
def teacher_create_attendance_request(request, classroom_id, session_id):
    classroom = get_object_or_404(Classroom, id=classroom_id, teacher=request.user)
    session = get_object_or_404(ClassSession, id=session_id, classroom=classroom)

    if request.method == 'POST':
        form = AttendanceRequestForm(request.POST)
        questions_form = SelectQuestionsForm(request.POST, classroom=classroom)
        request_type = request.POST.get('request_type', 'face_only')

        if form.is_valid():
            if request_type in ('question_only', 'face_and_question') and not questions_form.is_valid():
                messages.error(request, 'لطفاً حداقل یک سوال انتخاب کنید.')
                return redirect(request.path)
            
            attendance_request = form.save(commit=False)
            attendance_request.teacher = request.user
            attendance_request.classroom = classroom
            attendance_request.session = session
            attendance_request.save()

            if request_type in ('question_only', 'face_and_question'):
                for index, question in enumerate(questions_form.cleaned_data['questions'], 1):
                    AttendanceRequestQuestion.objects.create(attendance_request=attendance_request, question=question, order=index)

            messages.success(request, 'درخواست با موفقیت ایجاد شد.')
            return redirect('dashboard:teacher_request_results', request_id=attendance_request.id)
    else:
        form = AttendanceRequestForm()
        questions_form = SelectQuestionsForm(classroom=classroom)

    return render(request, 'dashboard/teacher/attendance_request_form.html', {
        'form': form, 'questions_form': questions_form, 'classroom': classroom, 'session': session
    })


@teacher_required
def teacher_request_results(request, request_id):
    attendance_request = get_object_or_404(AttendanceRequest, id=request_id, teacher=request.user)
    responses = attendance_request.responses.select_related('student').order_by('student__last_name')
    
    present_count = responses.filter(final_status='present').count()
    absent_count = responses.filter(final_status='absent').count()
    
    return render(request, 'dashboard/teacher/request_results.html', {
        'attendance_request': attendance_request, 'responses': responses,
        'present_count': present_count, 'absent_count': absent_count
    })


@teacher_required
def teacher_finish_request(request, request_id):
    attendance_request = get_object_or_404(AttendanceRequest, id=request_id, teacher=request.user, status='active')
    if request.method == 'POST':
        for response in attendance_request.responses.filter(auto_status='pending'):
            response.mark_no_response()
        attendance_request.status = 'finished'
        attendance_request.save()
        messages.success(request, 'درخواست با موفقیت پایان یافت.')
    return redirect('dashboard:teacher_request_results', request_id=attendance_request.id)


# ========== بخش هوش مصنوعی و بانک سوال معلم ==========
@teacher_required
def teacher_ai_new(request):
    # (منطق تولید سوال با هوش مصنوعی - همانند قبل)
    pass # برای خلاصه شدن کد، منطق قبلی را اینجا قرار دهید

@teacher_required
def teacher_question_bank(request):
    questions = Question.objects.filter(classroom__teacher=request.user).select_related('classroom').order_by('-created_at')
    return render(request, 'dashboard/teacher/question_bank.html', {'questions': questions})


@teacher_required
def teacher_question_manual_create(request):
    if request.method == 'POST':
        form = QuestionForm(request.POST, teacher=request.user)
        if form.is_valid():
            question = form.save(commit=False)
            question.created_by = request.user
            question.source = 'manual'
            question.is_approved = True
            question.save()
            messages.success(request, 'سوال ذخیره شد.')
            return redirect('dashboard:teacher_question_bank')
    else:
        form = QuestionForm(teacher=request.user)
    return render(request, 'dashboard/teacher/question_form.html', {'form': form})


# ========== بخش پاسخ‌دهی دانش‌آموز ==========
@login_required
def student_active_questions(request):
    if request.user.role != 'student':
        return redirect('dashboard:home')
    
    active_question_requests = AttendanceRequest.objects.filter(
        classroom__students=request.user, status='active', request_type__in=['question_only', 'face_and_question']
    ).select_related('classroom', 'teacher').prefetch_related('request_questions__question')
    
    question_items = []
    for req in active_question_requests:
        answered_count = StudentAnswer.objects.filter(attendance_request=req, student=request.user).count()
        question_items.append({
            'request': req, 'total_questions': req.request_questions.count(),
            'answered_count': answered_count, 'all_answered': answered_count >= req.request_questions.count()
        })
    
    return render(request, 'dashboard/student/student_questions.html', {'question_items': question_items})


@login_required
def student_submit_answer(request, request_id, question_id):
    if request.user.role != 'student' or request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'دسترسی غیرمجاز'}, status=403)
    
    try:
        attendance_request = AttendanceRequest.objects.get(id=request_id, classroom__students=request.user, status='active')
        question = Question.objects.get(id=question_id, attendance_requests=attendance_request)
    except (AttendanceRequest.DoesNotExist, Question.DoesNotExist):
        return JsonResponse({'success': False, 'message': 'یافت نشد'}, status=404)

    selected_choice = request.POST.get('choice')
    if selected_choice not in ['a', 'b', 'c', 'd']:
        return JsonResponse({'success': False, 'message': 'پاسخ نامعتبر'}, status=400)

    is_correct = selected_choice == question.correct_answer
    StudentAnswer.objects.update_or_create(
        question=question, student=request.user, attendance_request=attendance_request,
        defaults={'selected_choice': selected_choice, 'is_correct': is_correct}
    )
    
    return JsonResponse({'success': True, 'is_correct': is_correct})