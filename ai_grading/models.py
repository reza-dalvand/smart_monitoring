from django.db import models


class AIGradingJob(models.Model):
    """صف پایدار تصحیح تشریحی. OneToOne ⇒ جلوگیری از Job تکراری برای یک پاسخ."""
    class Status(models.TextChoices):
        PENDING = "pending", "در صف"
        RUNNING = "running", "در حال پردازش"
        SUCCEEDED = "succeeded", "موفق"
        FAILED = "failed", "ناموفق"

    answer = models.OneToOneField("examinations.StudentAnswer", on_delete=models.CASCADE,
                                  related_name="ai_job")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING,
                              db_index=True)
    provider = models.CharField(max_length=50, default="gapgpt")
    model_name = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    result = models.JSONField(null=True, blank=True)         # فقط پس از اعتبارسنجی JSON
    raw_response = models.TextField(blank=True)              # برای دیباگ، بدون کلید
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)