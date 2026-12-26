from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    # روتر اصلی
    path('', views.dashboard_home, name='home'),

    # === مسیرهای دانش‌آموز ===
    path('student/', views.student_dashboard, name='student_dashboard'),
    path('student/questions/active/', views.student_active_questions, name='student_active_questions'),
    
    # مسیرهای پاسخ به سوالات حذف شدند (چون ویوی متناظر در views.py وجود ندارد)
    # اگر بعداً ویوها را برگرداندید، این خطوط را هم فعال کنید:
    # path('student/questions/<int:request_id>/', views.student_answer_questions, name='student_answer_questions'),
    # path('student/questions/<int:request_id>/submit/<int:question_id>/', views.student_submit_answer, name='student_submit_answer'),
    # path('student/questions/<int:request_id>/result/', views.student_question_result, name='student_question_result'),

    # === مسیرهای معلم ===
    path('teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('teacher/schedule/', views.teacher_weekly_schedule, name='teacher_weekly_schedule'),
    path('teacher/classes/', views.teacher_active_classes, name='teacher_active_classes'),
    path('teacher/classes/<int:classroom_id>/', views.teacher_class_detail, name='teacher_class_detail'),
    path('teacher/classes/<int:classroom_id>/start/', views.teacher_start_session, name='teacher_start_session'),
    
    # مدیریت درخواست‌های حضور و غیاب/سوال
    path('teacher/classes/<int:classroom_id>/sessions/<int:session_id>/request/', views.teacher_create_attendance_request, name='teacher_create_attendance_request'),
    path('teacher/requests/<int:request_id>/', views.teacher_request_results, name='teacher_request_results'),
    path('teacher/requests/<int:request_id>/finish/', views.teacher_finish_request, name='teacher_finish_request'),

    # هوش مصنوعی و بانک سوال معلم
    path('teacher/ai/new/', views.teacher_ai_new, name='teacher_ai_new'),
    path('teacher/questions/', views.teacher_question_bank, name='teacher_question_bank'),
    path('teacher/questions/create/', views.teacher_question_manual_create, name='teacher_question_manual_create'),

]