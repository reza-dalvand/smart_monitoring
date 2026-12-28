from django.conf import settings
from django.db import models

from common.files import private_upload_path


class StudentReferencePhoto(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="face_references")
    image = models.ImageField(upload_to=private_upload_path("face_refs"))
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AttendanceFaceCheck(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در صف"
        RUNNING = "running", "در حال"
        DONE = "done", "انجام"
        FAILED = "failed", "ناموفق"
        SKIPPED = "skipped", "رد شد"

    submission = models.OneToOneField("attendance.AttendanceSubmission", on_delete=models.CASCADE, related_name="face_check")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    best_score = models.FloatField(null=True, blank=True)
    matched = models.BooleanField(null=True, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    processed_at = models.DateTimeField(null=True, blank=True)