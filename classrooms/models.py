from django.conf import settings
from django.db import models


class Classroom(models.Model):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name="classrooms",
                                limit_choices_to={"role": "teacher"})
    name = models.CharField(max_length=100)          # آزاد: A10، کلاس شبکه، گروه اول ...
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["teacher", "name"], name="uniq_classroom_name_per_teacher"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class ClassroomMembership(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "فعال"
        SUSPENDED = "suspended", "معلق (معلم غیرفعال)"
        REMOVED = "removed", "حذف‌شده"

    classroom = models.ForeignKey(Classroom, on_delete=models.PROTECT, related_name="memberships")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                related_name="memberships",
                                limit_choices_to={"role": "student"})
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    joined_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name="+")
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            # هر دانش‌آموز در هر لحظه فقط یک عضویت جاری (فعال یا معلق) دارد.
            models.UniqueConstraint(
                fields=["student"],
                condition=models.Q(status__in=["active", "suspended"]),
                name="uniq_current_membership_per_student",
            ),
        ]
        indexes = [models.Index(fields=["classroom", "status"])]