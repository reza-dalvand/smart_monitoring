"""
بانک سؤالات تخصصی رشته شبکه و نرم‌افزار هنرستان.
این اپ فقط بانک سؤال را مدیریت می‌کند و هیچ وابستگی‌ای به اپ teacher ندارد
تا وابستگی حلقوی ایجاد نشود. اتصال آزمون از سمت teacher انجام می‌شود.
پایه تحصیلی از همان GRADE_CHOICES موجود در dashboard.Classroom استفاده می‌کند.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models

from dashboard.models import Classroom
from .constants import (
    QuestionType, BankQuestionStatus, BankQuestionVisibility,
    BankDifficulty, BookField, MCQ_OPTION_COUNT,
)


class CurriculumBook(models.Model):
    """درس (کتاب تخصصی) — متعلق به یک مدرسه و رشته."""
    school = models.ForeignKey(
        'national.School', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='curriculum_books',
        verbose_name='مدرسه',
    )
    title = models.CharField(max_length=200, verbose_name='نام درس')
    grade = models.CharField(
        max_length=2, choices=Classroom.GRADE_CHOICES,
        default='10', verbose_name='پایه تحصیلی',
    )
    field = models.CharField(
        max_length=30, choices=BookField.CHOICES,
        default=BookField.NETWORK_SOFTWARE, verbose_name='رشته',
    )
    description = models.TextField(blank=True, default='', verbose_name='توضیحات')
    is_active = models.BooleanField(default=True, verbose_name='فعال')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'درس'
        verbose_name_plural = 'درس‌ها'
        ordering = ['school', 'grade', 'title']
        constraints = [
            models.UniqueConstraint(
                fields=['title', 'grade', 'field'],
                name='uniq_book_title_grade_field',
            ),
        ]

    def __str__(self):
        return f'{self.title} ({self.get_grade_display()})'


class CurriculumModule(models.Model):
    """پودمان کتاب"""
    book = models.ForeignKey(
        CurriculumBook, on_delete=models.CASCADE,
        related_name='modules', verbose_name='کتاب',
    )
    number = models.PositiveSmallIntegerField(verbose_name='شماره پودمان')
    title = models.CharField(max_length=200, verbose_name='عنوان پودمان')
    description = models.TextField(blank=True, default='', verbose_name='توضیحات')
    is_active = models.BooleanField(default=True, verbose_name='فعال')

    class Meta:
        verbose_name = 'پودمان'
        verbose_name_plural = 'پودمان‌ها'
        ordering = ['book', 'number']
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'number'], name='uniq_module_book_number',
            ),
        ]

    def __str__(self):
        return f'{self.book.title} — پودمان {self.number}: {self.title}'


class BankQuestion(models.Model):
    """سؤال بانک (چهارگزینه‌ای یا تشریحی)"""
    question_type = models.CharField(
        max_length=10, choices=QuestionType.CHOICES,
        default=QuestionType.MCQ, verbose_name='نوع سؤال',
    )
    text = models.TextField(verbose_name='متن سؤال')
    module = models.ForeignKey(
        CurriculumModule, on_delete=models.PROTECT,
        related_name='questions', null=True, blank=True,
        verbose_name='پودمان (اختیاری)',
    )
    image = models.ImageField(
        upload_to='question_images/%Y/%m/',
        null=True, blank=True,
        verbose_name='تصویر سؤال (اختیاری)',
    )
    topic = models.CharField(max_length=200, blank=True, default='', verbose_name='موضوع')
    difficulty = models.CharField(
        max_length=10, choices=BankDifficulty.CHOICES,
        default=BankDifficulty.MEDIUM, verbose_name='درجه سختی',
    )
    suggested_score = models.FloatField(
        default=1.0, validators=[MinValueValidator(0.0)],
        verbose_name='بارم پیشنهادی',
    )
    standard_answer = models.TextField(
        blank=True, default='', verbose_name='پاسخ استاندارد (تشریحی)',
    )
    explanation = models.TextField(blank=True, default='', verbose_name='توضیحات تکمیلی')
    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='bank_questions',
        verbose_name='ایجادکننده',
    )
    visibility = models.CharField(
        max_length=10, choices=BankQuestionVisibility.CHOICES,
        default=BankQuestionVisibility.PRIVATE, verbose_name='اشتراک',
    )
    status = models.CharField(
        max_length=10, choices=BankQuestionStatus.CHOICES,
        default=BankQuestionStatus.DRAFT, verbose_name='وضعیت',
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='approved_bank_questions',
        verbose_name='تأییدکننده',
    )
    approved_at = models.DateTimeField(null=True, blank=True, verbose_name='زمان تأیید')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'سؤال بانک'
        verbose_name_plural = 'بانک سؤالات'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'visibility']),
            models.Index(fields=['question_type']),
        ]
        permissions = [
            ('manage_bank', 'مدیریت کامل بانک سؤالات'),
            ('review_bank_question', 'تأیید یا رد سؤالات بانک'),
        ]

    def __str__(self):
        return f'[{self.get_question_type_display()}] {self.text[:60]}'

    @property
    def book(self):
        return self.module.book if self.module else None

    @property
    def grade(self):
        return self.module.book.grade if self.module else None

    @property
    def is_mcq(self):
        return self.question_type == QuestionType.MCQ

    @property
    def is_essay(self):
        return self.question_type == QuestionType.ESSAY

    @property
    def correct_option(self):
        """فقط سمت Backend؛ هرگز به مرورگر دانش‌آموز ارسال نشود."""
        return self.options.filter(is_correct=True).first()

    def approval_errors(self):
        """کنترل آمادگی سؤال برای تأیید (ادمین/سرویس)."""
        errors = []
        if not self.text.strip():
            errors.append('متن سؤال خالی است.')
        if self.is_mcq:
            opts = list(self.options.all())
            if len(opts) != MCQ_OPTION_COUNT:
                errors.append(f'سؤال چهارگزینه‌ای باید دقیقاً {MCQ_OPTION_COUNT} گزینه داشته باشد.')
            if sum(1 for o in opts if o.is_correct) != 1:
                errors.append('باید دقیقاً یک گزینه صحیح مشخص شود.')
        elif self.is_essay:
            if not self.standard_answer.strip():
                errors.append('پاسخ استاندارد برای سؤال تشریحی الزامی است.')
            if not self.rubrics.exists():
                errors.append('حداقل یک معیار تصحیح (بارم‌بندی) لازم است.')
            rubric_sum = sum(r.max_score for r in self.rubrics.all())
            if self.rubrics.exists() and abs(rubric_sum - self.suggested_score) > 0.01:
                errors.append('مجموع بارم معیارها با بارم پیشنهادی برابر نیست.')
        return errors

    def clean(self):
        if self.is_essay and self.status == BankQuestionStatus.APPROVED:
            if not self.standard_answer.strip():
                raise ValidationError({'standard_answer': 'برای تأیید سؤال تشریحی، پاسخ استاندارد لازم است.'})


class QuestionOption(models.Model):
    """گزینه سؤال چهارگزینه‌ای"""
    question = models.ForeignKey(
        BankQuestion, on_delete=models.CASCADE,
        related_name='options', verbose_name='سؤال',
    )
    order = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(MCQ_OPTION_COUNT)],
        verbose_name='شماره گزینه',
    )
    text = models.CharField(max_length=500, verbose_name='متن گزینه')
    is_correct = models.BooleanField(default=False, verbose_name='گزینه صحیح')

    class Meta:
        verbose_name = 'گزینه'
        verbose_name_plural = 'گزینه‌ها'
        ordering = ['order']
        constraints = [
            models.UniqueConstraint(
                fields=['question', 'order'], name='uniq_option_question_order',
            ),
        ]

    def __str__(self):
        return f'گزینه {self.order}: {self.text[:40]}'


class QuestionRubric(models.Model):
    """معیار تصحیح سؤال تشریحی (بارم‌بندی)"""
    question = models.ForeignKey(
        BankQuestion, on_delete=models.CASCADE,
        related_name='rubrics', verbose_name='سؤال',
    )
    title = models.CharField(max_length=200, verbose_name='عنوان معیار')
    description = models.TextField(blank=True, default='', verbose_name='توضیح معیار')
    expected_concept = models.TextField(verbose_name='مفهوم مورد انتظار')
    max_score = models.FloatField(
        default=0.5, validators=[MinValueValidator(0.0)],
        verbose_name='حداکثر نمره معیار',
    )
    order = models.PositiveSmallIntegerField(default=1, verbose_name='ترتیب')

    class Meta:
        verbose_name = 'معیار تصحیح'
        verbose_name_plural = 'معیارهای تصحیح'
        ordering = ['order', 'id']

    def __str__(self):
        return f'{self.title} ({self.max_score})'