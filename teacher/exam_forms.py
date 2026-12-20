"""فرم تنظیمات آزمون هوشمند (پنل معلم)."""
from django import forms

from question_bank.models import CurriculumBook, CurriculumModule
from .models import Assessment


class AssessmentSettingsForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = [
            'title', 'classroom', 'topic', 'book', 'module',
            'duration_minutes', 'total_score', 'start_time', 'end_time',
            'max_attempts', 'randomize_questions', 'show_result',
            'allow_guest_access', 'guest_require_class_match',
            'monitoring_enabled', 'show_exit_warning',
            'max_allowed_exits', 'exit_flag_threshold', 'auto_submit_on_violation',
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 't-form-control'}),
            'classroom': forms.Select(attrs={'class': 't-form-control'}),
            'topic': forms.TextInput(attrs={'class': 't-form-control'}),
            'book': forms.Select(attrs={'class': 't-form-control', 'id': 'id_book'}),
            'module': forms.Select(attrs={'class': 't-form-control', 'id': 'id_module'}),
            'duration_minutes': forms.NumberInput(attrs={'class': 't-form-control', 'min': '1'}),
            'total_score': forms.NumberInput(attrs={'class': 't-form-control', 'step': '0.25', 'min': '0'}),
            'start_time': forms.DateTimeInput(attrs={'class': 't-form-control', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'end_time': forms.DateTimeInput(attrs={'class': 't-form-control', 'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'max_attempts': forms.NumberInput(attrs={'class': 't-form-control', 'min': '1'}),
            'max_allowed_exits': forms.NumberInput(attrs={'class': 't-form-control', 'min': '0'}),
            'exit_flag_threshold': forms.NumberInput(attrs={'class': 't-form-control', 'min': '0'}),
        }

    def __init__(self, *args, scope=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['classroom'].required = False
        self.fields['classroom'].empty_label = '— بدون کلاس (آزمون مهمان) —'
        if scope is not None:
            self.fields['classroom'].queryset = scope.filter_classes()
        self.fields['book'].queryset = CurriculumBook.objects.filter(is_active=True)
        self.fields['book'].required = False
        self.fields['module'].queryset = (
            CurriculumModule.objects.filter(is_active=True).select_related('book'))
        self.fields['module'].required = False
        for name in ['randomize_questions', 'show_result', 'allow_guest_access',
                     'guest_require_class_match', 'monitoring_enabled',
                     'show_exit_warning', 'auto_submit_on_violation']:
            self.fields[name].widget.attrs['class'] = 'form-check-input'
        for f in ('start_time', 'end_time'):
            self.fields[f].input_formats = ['%Y-%m-%dT%H:%M']

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('start_time')
        end = cleaned.get('end_time')
        if start and end and end <= start:
            raise forms.ValidationError('زمان پایان باید بعد از زمان شروع باشد.')
        return cleaned