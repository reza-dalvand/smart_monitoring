from django.conf import settings
from django.db import models
from django.utils import timezone

from common.files import private_upload_path


class Examination(models.Model):
    class ResultsPolicy(models.TextChoices):
        IMMEDIATE = "immediate", "بلافاصله پس از پایان"
        AFTER_CLOSE = "after_close", "پس از بسته‌شدن آزمون"
        MANUAL = "manual", "انتشار دستی توسط معلم"

    classroom = models.ForeignKey("classrooms.Classroom", on_delete=models.PROTECT,
                                  related_name="examinations")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="+")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=30)
    total_score = models.DecimalField(max_digits=5, decimal_places=2, default=20)
    is_published = models.BooleanField(default=False)
    max_attempts = models.PositiveIntegerField(default=1)
    shuffle_questions = models.BooleanField(default=False)
    results_policy = models.CharField(max_length=12, choices=ResultsPolicy.choices,
                                      default=ResultsPolicy.IMMEDIATE)
    results_published = models.BooleanField(default=False)   # برای policy=manual
    show_correct_answers = models.BooleanField(default=False)
    require_attendance = models.BooleanField(default=False)
    attendance_request = models.ForeignKey("attendance.AttendanceRequest", on_delete=models.SET_NULL,
                                           null=True, blank=True, related_name="examinations")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-starts_at"]
        constraints = [models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")),
                                              name="exam_ends_after_starts")]


class Question(models.Model):
    class Kind(models.TextChoices):
        MCQ = "mcq", "چهارگزینه‌ای"
        ESSAY = "essay", "تشریحی"

    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="questions")
    order = models.PositiveIntegerField()
    kind = models.CharField(max_length=5, choices=Kind.choices)
    text = models.TextField()
    image = models.ImageField(upload_to=private_upload_path("exam_questions"), null=True, blank=True)
    score = models.DecimalField(max_digits=5, decimal_places=2)
    # مخصوص تشریحی — فقط در Backend و پنل معلم:
    expected_answer = models.TextField(blank=True)
    rubric = models.TextField(blank=True)
    grading_notes = models.TextField(blank=True)
    allow_text = models.BooleanField(default=True)
    allow_file = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["examination", "order"], name="uniq_question_order"),
            models.CheckConstraint(condition=models.Q(score__gt=0), name="question_score_positive"),
        ]


class QuestionOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    order = models.PositiveIntegerField()                    # ۱ تا ۴
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)          # هرگز به کلاینت دانش‌آموز نمی‌رود

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(fields=["question", "order"], name="uniq_option_order"),
            models.CheckConstraint(condition=models.Q(order__gte=1, order__lte=4),
                                   name="option_order_1_to_4"),
            models.UniqueConstraint(fields=["question"], condition=models.Q(is_correct=True),
                                   name="uniq_correct_option_per_question"),
        ]


class ExamAttempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "در حال انجام"
        SUBMITTED = "submitted", "ثبت‌شده"
        EXPIRED = "expired", "منقضی"

    examination = models.ForeignKey(Examination, on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name="exam_attempts")
    number = models.PositiveIntegerField(default=1)
    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()                      # فقط سرور محاسبه می‌کند
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    mcq_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    essay_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    total_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    results_visible = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["examination", "student", "number"],
                                               name="uniq_attempt_number")]


class StudentAnswer(models.Model):
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="answers")
    selected_option = models.ForeignKey(QuestionOption, on_delete=models.SET_NULL,
                                        null=True, blank=True, related_name="+")
    text = models.TextField(blank=True)
    is_correct = models.BooleanField(null=True, blank=True)  # MCQ، پس از تصحیح خودکار
    ai_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    final_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                  null=True, blank=True, related_name="+")
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["attempt", "question"],
                                               name="uniq_answer_per_question")]


class StudentAnswerFile(models.Model):
    answer = models.ForeignKey(StudentAnswer, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(upload_to=private_upload_path("exam_answers"))
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)