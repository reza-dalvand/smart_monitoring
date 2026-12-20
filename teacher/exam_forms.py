"""فرم‌های آزمون هوشمند (پنل معلم) — فقط آزمون مهمان + تاریخ شمسی.

تاریخ‌ها در UI به‌صورت شمسی (جلالی) گرفته/نمایش داده می‌شوند و در دیتابیس
به‌صورت میلادیِ timezone-aware (Asia/Tehran) ذخیره می‌شوند.
"""
import datetime

import jdatetime
from django import forms
from django.utils import timezone

from question_bank.constants import QuestionType
from question_bank.models import BankQuestion
from .models import Assessment

_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
_JALALI_FORMATS = ('%Y/%m/%d %H:%M', '%Y/%m/%d %H:%M:%S', '%Y/%m/%d')


def to_jalali_str(value, fmt='%Y/%m/%d %H:%M'):
    """datetime میلادی → رشته شمسی برای نمایش اولیه در فرم."""
    if not value:
        return ''
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return jdatetime.datetime.fromgregorian(datetime=value).strftime(fmt)


class JalaliDateTimeField(forms.Field):
    """ورودی شمسی مثل «۱۴۰۵/۰۹/۲۹ ۱۴:۳۰» → datetime میلادی aware."""

    def to_python(self, value):
        if value in self.empty_values:
            return None
        if isinstance(value, datetime.datetime):
            return value
        text = str(value).strip().translate(_DIGITS)
        text = text.replace('-', '/').replace('\u200c', ' ')
        text = ' '.join(text.split())
        for fmt in _JALALI_FORMATS:
            try:
                jalali_dt = jdatetime.datetime.strptime(text, fmt)
            except ValueError:
                continue
            gregorian = jalali_dt.togregorian()
            if timezone.is_naive(gregorian):
                gregorian = timezone.make_aware(
                    gregorian, timezone.get_current_timezone())
            return gregorian
        raise forms.ValidationError(
            'تاریخ/ساعت شمسی نامعتبر است. نمونه صحیح: ۱۴۰۵/۰۹/۲۹ ۱۴:۳۰')


class AssessmentSettingsForm(forms.ModelForm):
    """تنظیمات آزمون مهمان — بدون کلاس/موضوع/کتاب/پودمان."""

    start_time = JalaliDateTimeField(
        required=False, label='زمان شروع (شمسی)',
        widget=forms.TextInput(attrs={
            'class': 't-form-control jalali-dtp', 'autocomplete': 'off',
            'placeholder': 'مثلاً ۱۴۰۵/۰۹/۲۹ ۱۴:۳۰'}))
    end_time = JalaliDateTimeField(
        required=False, label='زمان پایان (شمسی)',
        widget=forms.TextInput(attrs={
            'class': 't-form-control jalali-dtp', 'autocomplete': 'off',
            'placeholder': 'مثلاً ۱۴۰۵/۰۹/۲۹ ۱۶:۰۰'}))

    class Meta:
        model = Assessment
        fields = [
            'title', 'duration_minutes', 'total_score', 'start_time', 'end_time',
            'max_attempts', 'randomize_questions', 'show_result',
            'monitoring_enabled', 'show_exit_warning',
            'max_allowed_exits', 'exit_flag_threshold', 'auto_submit_on_violation',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 't-form-control'}),
            'duration_minutes': forms.NumberInput(attrs={'class': 't-form-control', 'min': '1'}),
            'total_score': forms.NumberInput(attrs={'class': 't-form-control', 'step': '0.25', 'min': '0'}),
            'max_attempts': forms.NumberInput(attrs={'class': 't-form-control', 'min': '1'}),
            'max_allowed_exits': forms.NumberInput(attrs={'class': 't-form-control', 'min': '0'}),
            'exit_flag_threshold': forms.NumberInput(attrs={'class': 't-form-control', 'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ['randomize_questions', 'show_result', 'monitoring_enabled',
                     'show_exit_warning', 'auto_submit_on_violation']:
            self.fields[name].widget.attrs['class'] = 'form-check-input'
        if not self.is_bound:
            for name in ('start_time', 'end_time'):
                value = getattr(self.instance, name, None)
                if value:
                    self.initial[name] = to_jalali_str(value)

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        if start and end and end <= start:
            raise forms.ValidationError('زمان پایان باید بعد از زمان شروع باشد.')
        return cleaned


class ExamPrivateQuestionForm(forms.ModelForm):
    """سؤال اختصاصی آزمون — بدون کتاب/پودمان/پایه/موضوع/دشواری/معیار.

    فقط: نوع، متن، تصویر، بارم، پاسخ استاندارد (تشریحی) و توضیح اختیاری.
    سؤال همیشه خصوصی (private) و متعلق به سازنده است.
    """

    class Meta:
        model = BankQuestion
        fields = ['question_type', 'text', 'image', 'suggested_score',
                  'standard_answer', 'explanation']
        widgets = {
            'question_type': forms.HiddenInput(),
            'text': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'image': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'suggested_score': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.25', 'min': '0'}),
            'standard_answer': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'explanation': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }
        labels = {
            'text': 'متن سؤال',
            'image': 'تصویر سؤال (اختیاری)',
            'suggested_score': 'بارم سؤال',
            'standard_answer': 'پاسخ استاندارد',
            'explanation': 'توضیحات تکمیلی (اختیاری)',
        }

    def clean_question_type(self):
        value = self.cleaned_data.get('question_type')
        if value not in dict(QuestionType.CHOICES):
            raise forms.ValidationError('نوع سؤال نامعتبر است.')
        return value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('question_type') == QuestionType.ESSAY:
            if not (cleaned.get('standard_answer') or '').strip():
                self.add_error('standard_answer',
                               'پاسخ استاندارد برای سؤال تشریحی الزامی است.')
        return cleaned