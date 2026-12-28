from django.conf import settings
from django.db import models

from common.files import private_upload_path


class AttendanceRequest(models.Model):
    classroom = models.ForeignKey("classrooms.Classroom", on_delete=models.PROTECT,
                                  related_name="attendance_requests")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="+")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-starts_at"]
        constraints = [models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")),
                                              name="attendance_ends_after_starts")]


class AttendanceSubmission(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس (قابل ویرایش)"
        FINALIZED = "finalized", "نهایی (قفل)"

    class Verdict(models.TextChoices):
        PENDING = "pending", "در انتظار بررسی"
        PRESENT = "present", "حاضر"
        ABSENT = "absent", "غایب"

    request = models.ForeignKey(AttendanceRequest, on_delete=models.PROTECT,
                                related_name="submissions")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name="attendance_submissions")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    verdict = models.CharField(max_length=10, choices=Verdict.choices, default=Verdict.PENDING)
    finalized_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=0)        # هر بازکردن مجدد معلم +۱
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["request", "student"],
                                               name="uniq_attendance_submission")]


class AttendanceImage(models.Model):
    submission = models.ForeignKey(AttendanceSubmission, on_delete=models.CASCADE,
                                   related_name="images")
    image = models.ImageField(upload_to=private_upload_path("attendance"))
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)


class AttendanceHistory(models.Model):
    class Action(models.TextChoices):
        IMAGE_ADDED = "image_added", "افزودن تصویر"
        IMAGE_REMOVED = "image_removed", "حذف تصویر"
        FINALIZED = "finalized", "ارسال نهایی"
        REOPENED = "reopened", "بازکردن مجدد توسط معلم"
        VERDICT_SET = "verdict_set", "ثبت/اصلاح وضعیت حضور"

    submission = models.ForeignKey(AttendanceSubmission, on_delete=models.CASCADE,
                                   related_name="history")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                              null=True, related_name="+")
    action = models.CharField(max_length=15, choices=Action.choices)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]