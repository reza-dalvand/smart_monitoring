"""
مدل‌های سیستم مدیریت مدرسه (نسخه سبک‌شده)
فقط مدل‌های ضروری برای اتصال دانش‌آموز و معلم به مدرسه باقی مانده‌اند.
"""
import logging
from django.conf import settings
from django.db import models

logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════
# مدل پایه مدرسه (برای اتصال دانش‌آموز و معلم)
# ══════════════════════════════════════════════════════════
class School(models.Model):
    """
    اطلاعات پایه مدرسه.
    """
    name = models.CharField(max_length=255, verbose_name='نام مدرسه')
    code = models.CharField(max_length=50, unique=True, verbose_name='کد مدرسه')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    
    # اگر فیلدهای دیگری مثل آدرس داشتید و می‌خواهید نگه دارید، اینجا اضافه کنید.
    # address = models.TextField(blank=True, verbose_name='آدرس')

    class Meta:
        verbose_name = 'مدرسه'
        verbose_name_plural = 'مدارس'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.code})"


# ══════════════════════════════════════════════════════════
# وضعیت تحصیلی دانش‌آموز در مدرسه (حذف فیزیکی ممنوع — فقط تغییر وضعیت)
# ══════════════════════════════════════════════════════════
class StudentSchoolStatus(models.Model):
    """
    وضعیت دانش‌آموز در یک مدرسه.
    """
    STATUS_CHOICES = (
        ('active', 'فعال'),
        ('graduated', 'فارغ‌التحصیل'),
        ('transferred', 'انتقال یافته'),
        ('suspended', 'تعلیق شده'),
    )

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='school_statuses',
        limit_choices_to={'role': 'student'},
        verbose_name='دانش‌آموز',
    )
    
    # اشاره مستقیم به کلاس School در همین فایل
    school = models.ForeignKey(
        School, 
        on_delete=models.CASCADE,
        related_name='student_statuses',
        verbose_name='مدرسه',
    )
    
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active',
        verbose_name='وضعیت',
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='student_status_changes',
        verbose_name='تغییر توسط',
    )
    reason = models.TextField(
        blank=True, default='',
        verbose_name='دلیل تغییر',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'وضعیت دانش‌آموز در مدرسه'
        verbose_name_plural = 'وضعیت‌های دانش‌آموزان در مدارس'
        unique_together = ('student', 'school')

    def __str__(self):
        return f'{self.student.username} - {self.get_status_display()}'