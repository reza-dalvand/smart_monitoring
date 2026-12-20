"""
مدل‌های جدید ماژول معلم.
این مدل‌ها مکمل مدل‌های موجود هستند.
از مدل‌های موجود (Classroom, ClassSession, Question, ...) استفاده می‌شود.
"""
import secrets

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from .constants import (
    SessionStatus,
    ParticipationLevel,
    ParticipationSource,
    AssessmentStatus,
    AssessmentQuestionStatus,
    HomeworkStatus,
    SubmissionStatus,
    FeedbackType,
    FollowUpSuggestionStatus,
    QuestionDifficulty,
    ExamAttemptStatus,
    AnswerGradingStatus,
    MonitoringEventType,
    GradeSource,
)



# ══════════════════════════════════════════════════════════
#  1. Session Enhancement (فیلدهای جدید برای ClassSession)
#     بدون حذف مدل موجود، فیلدهای جدید اضافه می‌شوند
# ══════════════════════════════════════════════════════════
class SessionExtension(models.Model):
    """
    فیلدهای تکمیلی برای جلسه آموزشی.
    به‌جای تغییر مستقیم ClassSession (که وابستگی‌های زیادی دارد)،
    از یک مدل الحاقی استفاده می‌کنیم.
    """
    session = models.OneToOneField(
        'dashboard.ClassSession',
        on_delete=models.CASCADE,
        related_name='extension',
        verbose_name='جلسه',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='session_extensions',
        limit_choices_to={'role': 'teacher'},
        verbose_name='معلم',
    )
    status = models.CharField(
        max_length=20,
        choices=SessionStatus.CHOICES,
        default=SessionStatus.SCHEDULED,
        verbose_name='وضعیت جلسه',
    )
    subject = models.CharField(
        max_length=200, blank=True, default='',
        verbose_name='درس',
    )
    learning_objectives = models.TextField(
        blank=True, default='',
        verbose_name='اهداف یادگیری',
    )
    description = models.TextField(
        blank=True, default='',
        verbose_name='توضیحات',
    )
    started_at = models.DateTimeField(
        null=True, blank=True,
        verbose_name='زمان شروع',
    )
    ended_at = models.DateTimeField(
        null=True, blank=True,
        verbose_name='زمان پایان',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'اطلاعات تکمیلی جلسه'
        verbose_name_plural = 'اطلاعات تکمیلی جلسات'

    def __str__(self):
        return f'جلسه {self.session_id} - {self.get_status_display()}'


# ══════════════════════════════════════════════════════════
#  2. ParticipationRecord
#     مشارکت ≠ حضور
# ══════════════════════════════════════════════════════════
class ParticipationRecord(models.Model):
    """
    رکورد مشارکت دانش‌آموز در یک جلسه.
    مشارکت می‌تواند دستی (توسط معلم) یا خودکار باشد.
    """
    session = models.ForeignKey(
        'dashboard.ClassSession',
        on_delete=models.CASCADE,
        related_name='participation_records',
        verbose_name='جلسه',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='participation_records',
        limit_choices_to={'role': 'student'},
        verbose_name='دانش‌آموز',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='recorded_participations',
        verbose_name='معلم',
    )
    level = models.CharField(
        max_length=10,
        choices=ParticipationLevel.CHOICES,
        verbose_name='سطح مشارکت',
    )
    score = models.FloatField(
        null=True, blank=True,
        verbose_name='امتیاز مشارکت (0-100)',
    )
    source = models.CharField(
        max_length=30,
        choices=ParticipationSource.CHOICES,
        default=ParticipationSource.MANUAL,
        verbose_name='منبع ثبت',
    )
    note = models.TextField(
        blank=True, default='',
        verbose_name='یادداشت',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'رکورد مشارکت'
        verbose_name_plural = 'رکوردهای مشارکت'
        unique_together = ('session', 'student', 'source')
        ordering = ['-created_at']

    def __str__(self):
        return (
            f'{self.student.username} - '
            f'{self.get_level_display()} '
            f'({self.session_id})'
        )

    def save(self, *args, **kwargs):
        if self.level and self.score is None:
            self.score = ParticipationLevel.SCORE_MAP.get(
                self.level, 0
            )
        super().save(*args, **kwargs)


# ══════════════════════════════════════════════════════════
#  3. Assessment System
# ══════════════════════════════════════════════════════════
class Assessment(models.Model):
    """ارزیابی / آزمون"""
    title = models.CharField(
        max_length=200, verbose_name='عنوان',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_assessments',
        verbose_name='معلم',
    )
    classroom = models.ForeignKey(
        'dashboard.Classroom',
        on_delete=models.CASCADE,
        related_name='assessments',
        null=True, blank=True,
        verbose_name='کلاس (اختیاری)',
    )
    session = models.ForeignKey(
        'dashboard.ClassSession',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='assessments',
        verbose_name='جلسه مرتبط',
    )
    topic = models.CharField(
        max_length=200, blank=True, default='',
        verbose_name='موضوع',
    )
    status = models.CharField(
        max_length=20,
        choices=AssessmentStatus.CHOICES,
        default=AssessmentStatus.DRAFT,
        verbose_name='وضعیت',
    )
    duration_minutes = models.PositiveIntegerField(
        default=30, verbose_name='مدت (دقیقه)',
    )
    total_score = models.FloatField(
        default=20.0, verbose_name='نمره کل',
    )
    start_time = models.DateTimeField(
        null=True, blank=True, verbose_name='زمان شروع',
    )
    end_time = models.DateTimeField(
        null=True, blank=True, verbose_name='زمان پایان',
    )
    # تنظیمات
    randomize_questions = models.BooleanField(
        default=False, verbose_name='ترتیب تصادفی سوالات',
    )
    show_result = models.BooleanField(
        default=True, verbose_name='نمایش نتیجه به دانش‌آموز',
    )

        # ── فیلدهای جدید آزمون هوشمند (افزودنی — سازگار با داده‌های موجود) ──
    book = models.ForeignKey(
        'question_bank.CurriculumBook', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='assessments',
        verbose_name='کتاب تخصصی',
    )
    module = models.ForeignKey(
        'question_bank.CurriculumModule', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='assessments',
        verbose_name='پودمان',
    )
    max_attempts = models.PositiveSmallIntegerField(
        default=1, verbose_name='تعداد دفعات مجاز شرکت',
    )
    public_token = models.CharField(
        max_length=64, null=True, blank=True, unique=True, editable=False,
        verbose_name='توکن لینک آزمون',
    )
    allow_guest_access = models.BooleanField(
        default=True, verbose_name='شرکت با لینک عمومی (بدون ورود)',
    )
    guest_require_class_match = models.BooleanField(
        default=False, verbose_name='اعتبارسنجی تطابق نام کلاس واردشده',
    )
    monitoring_enabled = models.BooleanField(
        default=True, verbose_name='ثبت خروج از صفحه آزمون',
    )
    show_exit_warning = models.BooleanField(
        default=True, verbose_name='نمایش هشدار هنگام بازگشت',
    )
    max_allowed_exits = models.PositiveSmallIntegerField(
        default=3, verbose_name='تعداد خروج مجاز',
    )
    exit_flag_threshold = models.PositiveSmallIntegerField(
        default=5, verbose_name='آستانه خروج برای علامت‌گذاری',
    )
    auto_submit_on_violation = models.BooleanField(
        default=False, verbose_name='ارسال خودکار پس از عبور از حد تخلف',
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'ارزیابی'
        verbose_name_plural = 'ارزیابی‌ها'
        ordering = ['-created_at']

    def ensure_public_token(self):
        """تولید توکن امن لینک عمومی (یک‌بار، هنگام انتشار)"""
        if not self.public_token:
            self.public_token = secrets.token_urlsafe(32)
            self.save(update_fields=['public_token', 'updated_at'])
        return self.public_token

    @property
    def is_within_window(self):
        now = timezone.now()
        if self.start_time and now < self.start_time:
            return False
        if self.end_time and now > self.end_time:
            return False
        return True

    @property
    def is_available(self):
        """آیا آزمون الان قابل شروع است؟ (کنترل سمت سرور)"""
        return (
            self.status in (AssessmentStatus.PUBLISHED, AssessmentStatus.IN_PROGRESS)
            and self.is_within_window
        )

    def __str__(self):
        return f'{self.title} ({self.classroom.name if self.classroom else "آزمون مهمان"})'


class AssessmentQuestion(models.Model):
    """رابطه ارزیابی و سوال"""
    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.CASCADE,
        related_name='questions',
        verbose_name='ارزیابی',
    )
    question = models.ForeignKey(
        'dashboard.Question',
        on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='assessment_links',
        verbose_name='سوال کلاسیک (قدیمی)',
    )
    bank_question = models.ForeignKey(
        'question_bank.BankQuestion',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='assessment_links',
        verbose_name='سوال بانک تخصصی',
    )
    order = models.PositiveSmallIntegerField(default=1, verbose_name='ترتیب')
    score = models.FloatField(default=1.0, verbose_name='نمره سوال')
    difficulty = models.CharField(
        max_length=10,
        choices=QuestionDifficulty.CHOICES,
        default=QuestionDifficulty.MEDIUM,
        verbose_name='سطح دشواری',
    )

    class Meta:
        verbose_name = 'سوال ارزیابی'
        verbose_name_plural = 'سوالات ارزیابی‌ها'
        unique_together = ('assessment', 'question')
        ordering = ['order']
        constraints = [
            models.UniqueConstraint(
                fields=['assessment', 'bank_question'],
                condition=models.Q(bank_question__isnull=False),
                name='uniq_assessment_bank_question',
            ),
        ]

    def clean(self):
        """دقیقاً یکی از دو منبع سؤال باید مشخص باشد."""
        has_legacy = self.question_id is not None
        has_bank = self.bank_question_id is not None
        if has_legacy == has_bank:
            raise ValidationError(
                'هر ردیف سؤال باید دقیقاً به یکی از «سؤال کلاسیک» یا «سؤال بانک» متصل باشد.'
            )

    @property
    def source(self):
        return 'bank' if self.bank_question_id else 'legacy'

    @property
    def text(self):
        if self.bank_question_id:
            return self.bank_question.text
        return self.question.text if self.question_id else ''

    @property
    def question_type(self):
        if self.bank_question_id:
            return self.bank_question.question_type
        return 'mcq'  # سؤالات کلاسیک همیشه چهارگزینه‌ای هستند

    def __str__(self):
        return f'سوال {self.order} - {self.assessment.title}'

    

class StudentAssessmentResponse(models.Model):
    """پاسخ دانش‌آموز به ارزیابی"""
    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.CASCADE,
        related_name='student_responses',
        verbose_name='ارزیابی',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assessment_responses',
        verbose_name='دانش‌آموز',
    )
    question = models.ForeignKey(
        'dashboard.Question',
        on_delete=models.CASCADE,
        related_name='assessment_student_responses',
        verbose_name='سوال',
    )
    selected_choice = models.CharField(
        max_length=1,
        choices=[('a', 'الف'), ('b', 'ب'), ('c', 'ج'), ('d', 'د')],
        verbose_name='گزینه انتخابی',
    )
    is_correct = models.BooleanField(
        default=False, verbose_name='پاسخ صحیح',
    )
    score = models.FloatField(
        null=True, blank=True, verbose_name='نمره',
    )
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'پاسخ دانش‌آموز به ارزیابی'
        verbose_name_plural = 'پاسخ‌های دانش‌آموزان به ارزیابی‌ها'
        unique_together = ('assessment', 'student', 'question')

    def __str__(self):
        return f'{self.student.username} - {self.assessment.title}'


# ══════════════════════════════════════════════════════════
#  4. Homework System
# ══════════════════════════════════════════════════════════
class Homework(models.Model):
    """تکلیف"""
    title = models.CharField(
        max_length=200, verbose_name='عنوان',
    )
    description = models.TextField(
        blank=True, default='', verbose_name='شرح تکلیف',
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_homeworks',
        verbose_name='معلم',
    )
    classroom = models.ForeignKey(
        'dashboard.Classroom',
        on_delete=models.CASCADE,
        related_name='homeworks',
        verbose_name='کلاس',
    )
    session = models.ForeignKey(
        'dashboard.ClassSession',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='homeworks',
        verbose_name='جلسه مرتبط',
    )
    topic = models.CharField(
        max_length=200, blank=True, default='',
        verbose_name='موضوع',
    )
    status = models.CharField(
        max_length=20,
        choices=HomeworkStatus.CHOICES,
        default=HomeworkStatus.ACTIVE,
        verbose_name='وضعیت',
    )
    deadline = models.DateTimeField(
        verbose_name='مهلت ارسال',
    )
    max_score = models.FloatField(
        default=20.0, verbose_name='حداکثر نمره',
    )
    attachment = models.FileField(
        upload_to='homework/attachments/',
        null=True, blank=True,
        verbose_name='پیوست',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'تکلیف'
        verbose_name_plural = 'تکالیف'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.classroom.name})'


class HomeworkSubmission(models.Model):
    """ارسال تکلیف توسط دانش‌آموز"""
    homework = models.ForeignKey(
        Homework,
        on_delete=models.CASCADE,
        related_name='submissions',
        verbose_name='تکلیف',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='homework_submissions',
        verbose_name='دانش‌آموز',
    )
    status = models.CharField(
        max_length=20,
        choices=SubmissionStatus.CHOICES,
        default=SubmissionStatus.NOT_SUBMITTED,
        verbose_name='وضعیت',
    )
    content = models.TextField(
        blank=True, default='',
        verbose_name='متن پاسخ',
    )
    attachment = models.FileField(
        upload_to='homework/submissions/',
        null=True, blank=True,
        verbose_name='فایل ارسالی',
    )
    score = models.FloatField(
        null=True, blank=True,
        verbose_name='نمره',
    )
    feedback = models.TextField(
        blank=True, default='',
        verbose_name='بازخورد معلم',
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='reviewed_submissions',
        verbose_name='بررسی‌کننده',
    )
    reviewed_at = models.DateTimeField(
        null=True, blank=True,
        verbose_name='زمان بررسی',
    )
    submitted_at = models.DateTimeField(
        null=True, blank=True,
        verbose_name='زمان ارسال',
    )

    class Meta:
        verbose_name = 'ارسال تکلیف'
        verbose_name_plural = 'ارسال‌های تکلیف'
        unique_together = ('homework', 'student')

    def __str__(self):
        return f'{self.student.username} - {self.homework.title}'


# ══════════════════════════════════════════════════════════
#  5. TeacherNote
# ══════════════════════════════════════════════════════════
class TeacherNote(models.Model):
    """یادداشت آموزشی خصوصی معلم برای دانش‌آموز"""
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='teacher_notes',
        verbose_name='معلم',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_notes',
        verbose_name='دانش‌آموز',
    )
    classroom = models.ForeignKey(
        'dashboard.Classroom',
        on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='teacher_notes',
        verbose_name='کلاس مرتبط',
    )
    content = models.TextField(verbose_name='متن یادداشت')
    is_sensitive = models.BooleanField(
        default=False,
        verbose_name='حساس (فقط با مجوز قابل مشاهده)',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'یادداشت معلم'
        verbose_name_plural = 'یادداشت‌های معلمان'
        ordering = ['-created_at']

    def __str__(self):
        return f'یادداشت {self.teacher.username} برای {self.student.username}'


# ══════════════════════════════════════════════════════════
#  6. TeacherFeedback
# ══════════════════════════════════════════════════════════
class TeacherFeedback(models.Model):
    """بازخورد معلم به دانش‌آموز"""
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='given_feedbacks',
        verbose_name='معلم',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_feedbacks',
        verbose_name='دانش‌آموز',
    )
    feedback_type = models.CharField(
        max_length=20,
        choices=FeedbackType.CHOICES,
        default=FeedbackType.GENERAL,
        verbose_name='نوع بازخورد',
    )
    score = models.FloatField(
        null=True, blank=True,
        verbose_name='نمره',
    )
    content = models.TextField(
        verbose_name='متن بازخورد',
    )
    # ارجاع به شیء مرتبط (اختیاری)
    related_assessment = models.ForeignKey(
        Assessment,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='feedbacks',
        verbose_name='ارزیابی مرتبط',
    )
    related_homework = models.ForeignKey(
        Homework,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='feedbacks',
        verbose_name='تکلیف مرتبط',
    )
    is_ai_draft = models.BooleanField(
        default=False,
        verbose_name='پیش‌نویس هوش مصنوعی',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'بازخورد معلم'
        verbose_name_plural = 'بازخوردهای معلمان'
        ordering = ['-created_at']

    def __str__(self):
        return f'بازخورد برای {self.student.username}'


# ══════════════════════════════════════════════════════════
#  7. FollowUpSuggestion
#     معلم فقط پیشنهاد می‌دهد، مدیریت با معاون/مدیر است
# ══════════════════════════════════════════════════════════
class FollowUpSuggestion(models.Model):
    """
    پیشنهاد پیگیری معلم.
    این مدل با FollowUpCase متفاوت است.
    معلم پیشنهاد می‌دهد → معاون/مدیر تصمیم می‌گیرد.
    """
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='followup_suggestions',
        verbose_name='معلم',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='received_suggestions',
        verbose_name='دانش‌آموز',
    )
    classroom = models.ForeignKey(
        'dashboard.Classroom',
        on_delete=models.CASCADE,
        related_name='followup_suggestions',
        verbose_name='کلاس',
    )
    reason = models.CharField(
        max_length=200,
        verbose_name='دلیل پیشنهاد',
    )
    details = models.TextField(
        blank=True, default='',
        verbose_name='توضیحات',
    )
    # داده‌های شواهد (Explainability)
    evidence = models.JSONField(
        default=dict, blank=True,
        verbose_name='شواهد (داده‌های پشتیبان)',
    )
    status = models.CharField(
        max_length=20,
        choices=FollowUpSuggestionStatus.CHOICES,
        default=FollowUpSuggestionStatus.SUBMITTED,
        verbose_name='وضعیت',
    )
    # ارجاع به FollowUpCase در صورت تبدیل
    converted_case = models.ForeignKey(
        'school.FollowUpCase',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='teacher_suggestions',
        verbose_name='پرونده مرتبط',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'پیشنهاد پیگیری معلم'
        verbose_name_plural = 'پیشنهادهای پیگیری معلمان'
        ordering = ['-created_at']

    def __str__(self):
        return (
            f'پیشنهاد {self.teacher.username} '
            f'برای {self.student.username}'
        )


# ══════════════════════════════════════════════════════════
#  10. Smart Exam System (تلاش، پاسخ، نظارت — مدل‌های تکمیلی)
#      مدل‌های قدیمی StudentAssessmentResponse دست‌نخورده باقی می‌مانند.
# ══════════════════════════════════════════════════════════
class AssessmentAttempt(models.Model):
    """
    یک تلاش شرکت در آزمون — برای هر دو مسیر:
    دانش‌آموز واردشده (student) و شرکت‌کننده مهمان با لینک (بدون حساب).
    """
    assessment = models.ForeignKey(
        Assessment, on_delete=models.CASCADE,
        related_name='attempts', verbose_name='آزمون',
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='assessment_attempts',
        verbose_name='حساب دانش‌آموز (اختیاری)',
    )
    first_name = models.CharField(max_length=100, verbose_name='نام')
    last_name = models.CharField(max_length=100, verbose_name='نام خانوادگی')
    class_name = models.CharField(
        max_length=100, blank=True, default='',
        verbose_name='نام کلاس (اظهارشده)',
    )
    attempt_number = models.PositiveSmallIntegerField(default=1, verbose_name='شماره تلاش')
    session_key = models.CharField(
        max_length=64, unique=True, editable=False,
        verbose_name='شناسه امن نشست',
    )
    status = models.CharField(
        max_length=20, choices=ExamAttemptStatus.CHOICES,
        default=ExamAttemptStatus.IN_PROGRESS, verbose_name='وضعیت',
    )
    started_at = models.DateTimeField(default=timezone.now, verbose_name='زمان شروع')
    deadline_at = models.DateTimeField(null=True, blank=True, verbose_name='مهلت پایان (سمت سرور)')
    submitted_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان ارسال')

    auto_score = models.FloatField(null=True, blank=True, verbose_name='نمره چهارگزینه‌ای')
    ai_score = models.FloatField(null=True, blank=True, verbose_name='مجموع نمره AI تشریحی')
    final_score = models.FloatField(null=True, blank=True, verbose_name='نمره نهایی')
    grading_status = models.CharField(
        max_length=20, choices=AnswerGradingStatus.CHOICES,
        default=AnswerGradingStatus.PENDING, verbose_name='وضعیت تصحیح',
    )

    exit_count = models.PositiveSmallIntegerField(default=0, verbose_name='تعداد خروج')
    total_exit_seconds = models.FloatField(default=0, verbose_name='مجموع مدت خروج (ثانیه)')
    first_exit_at = models.DateTimeField(null=True, blank=True, verbose_name='اولین خروج')
    last_exit_at = models.DateTimeField(null=True, blank=True, verbose_name='آخرین خروج')
    flagged = models.BooleanField(default=False, verbose_name='علامت‌گذاری نظارتی')
    teacher_note = models.TextField(blank=True, default='', verbose_name='یادداشت معلم')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'تلاش آزمون'
        verbose_name_plural = 'تلاش‌های آزمون'
        ordering = ['-started_at']
        indexes = [models.Index(fields=['assessment', 'status'])]
        constraints = [
            models.UniqueConstraint(
                fields=['assessment', 'student', 'attempt_number'],
                condition=models.Q(student__isnull=False),
                name='uniq_attempt_per_student_number',
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.session_key:
            self.session_key = secrets.token_urlsafe(32)
        if not self.deadline_at:
            from datetime import timedelta
            deadline = self.started_at + timedelta(minutes=self.assessment.duration_minutes)
            if self.assessment.end_time and self.assessment.end_time < deadline:
                deadline = self.assessment.end_time
            self.deadline_at = deadline
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()

    @property
    def remaining_seconds(self):
        """زمان باقی‌مانده فقط از ساعت سرور محاسبه می‌شود."""
        if not self.deadline_at:
            return 0
        return max(0, int((self.deadline_at - timezone.now()).total_seconds()))

    @property
    def is_time_over(self):
        return self.remaining_seconds <= 0

    def __str__(self):
        return f'{self.full_name} — {self.assessment.title} (تلاش {self.attempt_number})'


class AssessmentAnswer(models.Model):
    """پاسخ هر سؤال در یک تلاش — ذخیره idempotent با update_or_create."""
    attempt = models.ForeignKey(
        AssessmentAttempt, on_delete=models.CASCADE,
        related_name='answers', verbose_name='تلاش',
    )
    assessment_question = models.ForeignKey(
        AssessmentQuestion, on_delete=models.CASCADE,
        related_name='answers', verbose_name='سؤال آزمون',
    )
    selected_option = models.ForeignKey(
        'question_bank.QuestionOption', on_delete=models.SET_NULL,
        null=True, blank=True, verbose_name='گزینه انتخابی (بانک)',
    )
    selected_choice = models.CharField(
        max_length=1, blank=True, default='',
        verbose_name='گزینه انتخابی (کلاسیک a-d)',
    )
    text_answer = models.TextField(blank=True, default='', verbose_name='پاسخ تشریحی')

    is_correct = models.BooleanField(null=True, blank=True, verbose_name='صحیح (چهارگزینه‌ای)')
    auto_score = models.FloatField(null=True, blank=True, verbose_name='نمره خودکار')
    ai_score = models.FloatField(null=True, blank=True, verbose_name='نمره هوش مصنوعی')
    ai_feedback = models.JSONField(default=dict, blank=True, verbose_name='تحلیل AI')
    ai_confidence = models.FloatField(null=True, blank=True, verbose_name='اطمینان AI')
    needs_teacher_review = models.BooleanField(default=False, verbose_name='نیازمند بررسی معلم')
    teacher_score = models.FloatField(null=True, blank=True, verbose_name='نمره تأییدشده معلم')
    teacher_feedback = models.TextField(blank=True, default='', verbose_name='توضیح معلم')
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='graded_exam_answers',
        verbose_name='تصحیح‌کننده',
    )
    graded_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان تصحیح')
    grading_status = models.CharField(
        max_length=20, choices=AnswerGradingStatus.CHOICES,
        default=AnswerGradingStatus.PENDING, verbose_name='وضعیت تصحیح',
    )
    grading_attempts = models.PositiveSmallIntegerField(default=0, verbose_name='تعداد تلاش تصحیح')
    last_grading_error = models.TextField(blank=True, default='', verbose_name='آخرین خطای تصحیح')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'پاسخ آزمون'
        verbose_name_plural = 'پاسخ‌های آزمون'
        unique_together = ('attempt', 'assessment_question')
        ordering = ['assessment_question__order']

    @property
    def final_score(self):
        if self.teacher_score is not None:
            return self.teacher_score
        if self.ai_score is not None and self.grading_status in (
            AnswerGradingStatus.COMPLETED, AnswerGradingStatus.NEEDS_REVIEW,
        ):
            return self.ai_score
        return self.auto_score

    def __str__(self):
        return f'پاسخ سؤال {self.assessment_question_id} — تلاش {self.attempt_id}'


class AssessmentAnswerGradeLog(models.Model):
    """تاریخچه تغییر نمره (AI / معلم / سیستم)"""
    answer = models.ForeignKey(
        AssessmentAnswer, on_delete=models.CASCADE,
        related_name='grade_logs', verbose_name='پاسخ',
    )
    source = models.CharField(
        max_length=10, choices=GradeSource.CHOICES,
        default=GradeSource.SYSTEM, verbose_name='منبع',
    )
    old_score = models.FloatField(null=True, blank=True, verbose_name='نمره قبلی')
    new_score = models.FloatField(null=True, blank=True, verbose_name='نمره جدید')
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='exam_grade_changes',
        verbose_name='تغییردهنده',
    )
    note = models.TextField(blank=True, default='', verbose_name='توضیح')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'تاریخچه نمره'
        verbose_name_plural = 'تاریخچه نمرات'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_source_display()}: {self.old_score} → {self.new_score}'


class AssessmentMonitoringEvent(models.Model):
    """رویداد نظارتی با deduplication بر اساس event_uid"""
    attempt = models.ForeignKey(
        AssessmentAttempt, on_delete=models.CASCADE,
        related_name='monitoring_events', verbose_name='تلاش',
    )
    event_type = models.CharField(
        max_length=20, choices=MonitoringEventType.CHOICES,
        verbose_name='نوع رویداد',
    )
    event_uid = models.CharField(max_length=64, verbose_name='شناسه یکتای رویداد')
    occurred_at = models.DateTimeField(
        null=True, blank=True, verbose_name='زمان وقوع (کلاینت — صرفاً اطلاع)',
    )
    received_at = models.DateTimeField(auto_now_add=True, verbose_name='زمان دریافت سرور')
    duration_seconds = models.FloatField(
        null=True, blank=True, verbose_name='مدت خروج (ثانیه، محاسبه سرور)',
    )
    meta = models.JSONField(default=dict, blank=True, verbose_name='اطلاعات تکمیلی')

    class Meta:
        verbose_name = 'رویداد نظارتی'
        verbose_name_plural = 'رویدادهای نظارتی'
        unique_together = ('attempt', 'event_uid')
        ordering = ['received_at']

    def __str__(self):
        return f'{self.get_event_type_display()} — تلاش {self.attempt_id}'