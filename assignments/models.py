from django.conf import settings
from django.db import models
from django.utils import timezone

from common.files import private_upload_path


class Assignment(models.Model):
    classroom = models.ForeignKey("classrooms.Classroom", on_delete=models.PROTECT,
                                  related_name="assignments")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="+")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    published_at = models.DateTimeField(default=timezone.now)
    due_at = models.DateTimeField()
    total_score = models.DecimalField(max_digits=5, decimal_places=2, default=20)
    allow_files = models.BooleanField(default=True)
    allow_text = models.BooleanField(default=True)
    allow_resubmission = models.BooleanField(default=True)
    require_attendance = models.BooleanField(default=False)
    attendance_request = models.ForeignKey("attendance.AttendanceRequest", on_delete=models.SET_NULL,
                                           null=True, blank=True, related_name="assignments")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-published_at"]
        constraints = [models.CheckConstraint(condition=models.Q(total_score__gt=0),
                                              name="assignment_total_score_positive")]


class AssignmentSubmission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name="assignment_submissions")
    text = models.TextField(blank=True)
    first_submitted_at = models.DateTimeField(auto_now_add=True)
    last_submitted_at = models.DateTimeField(default=timezone.now)
    submit_count = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assignment", "student"],
                                               name="uniq_submission_per_student")]

    @property
    def is_late(self):
        return self.last_submitted_at > self.assignment.due_at


class AssignmentFile(models.Model):
    submission = models.ForeignKey(AssignmentSubmission, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(upload_to=private_upload_path("assignments"))
    original_name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    content_type = models.CharField(max_length=100, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)