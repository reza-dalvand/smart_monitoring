from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        SYSTEM = "system", "مدیر سیستم"
        TEACHER = "teacher", "معلم"
        STUDENT = "student", "دانش‌آموز"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)

    @property
    def is_system_admin(self):
        return self.role == self.Role.SYSTEM or self.is_superuser

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"


class TeacherProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="teacher_profile")
    must_change_password = models.BooleanField(default=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"پروفایل معلم {self.user.get_full_name() or self.user.username}"


class StudentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="student_profile")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"پروفایل دانش‌آموز {self.user.get_full_name() or self.user.username}"


class LoginAttempt(models.Model):
    """ثبت تلاش‌های ورود برای محدودسازی نرخ — مستقل از cache و بین workerها مشترک."""
    username = models.CharField(max_length=150, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    successful = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)