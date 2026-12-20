"""فرم‌های بانک سؤال (Bootstrap 5)."""
from django import forms
from django.forms import inlineformset_factory

from dashboard.models import Classroom
from national.models import School
from .constants import (
    QuestionType, BankDifficulty, BankQuestionStatus,
    BankQuestionVisibility, BookField, MCQ_OPTION_COUNT,
)
from .models import (
    BankQuestion, QuestionOption, QuestionRubric,
    CurriculumBook, CurriculumModule,
)
from .permissions import is_bank_manager, is_bank_designer


class BankQuestionFilterForm(forms.Form):
    """فیلتر مدرسه → رشته → درس → پودمان (آبشاری)."""
    q = forms.CharField(required=False, label='جست‌وجو',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'متن سؤال یا موضوع…'}))
    school = forms.ModelChoiceField(required=False, label='مدرسه',
        queryset=School.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_school'}))
    field = forms.ChoiceField(required=False, label='رشته',
        choices=[('', 'همه رشته‌ها')] + list(BookField.CHOICES),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_field'}))
    book = forms.ModelChoiceField(required=False, label='درس',
        queryset=CurriculumBook.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_book'}))
    module = forms.ModelChoiceField(required=False, label='پودمان',
        queryset=CurriculumModule.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_module'}))
    question_type = forms.ChoiceField(required=False, label='نوع سؤال',
        choices=[('', 'همه انواع')] + list(QuestionType.CHOICES),
        widget=forms.Select(attrs={'class': 'form-select'}))
    difficulty = forms.ChoiceField(required=False, label='درجه سختی',
        choices=[('', 'همه')] + list(BankDifficulty.CHOICES),
        widget=forms.Select(attrs={'class': 'form-select'}))

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        data = self.data if self.is_bound else {}
        school_id = data.get('school') or ''
        field_val = data.get('field') or ''
        book_qs = CurriculumBook.objects.filter(is_active=True)
        if school_id:
            book_qs = book_qs.filter(school_id=school_id)
        if field_val:
            book_qs = book_qs.filter(field=field_val)
        self.fields['book'].queryset = book_qs.order_by('title')
        book_id = data.get('book') or ''
        mod_qs = CurriculumModule.objects.filter(is_active=True)
        if book_id:
            mod_qs = mod_qs.filter(book_id=book_id)
        self.fields['module'].queryset = mod_qs.select_related('book').order_by('book', 'number')
        if user is not None and (is_bank_manager(user) or is_bank_designer(user)):
            self.fields['status'] = forms.ChoiceField(
                required=False, label='وضعیت',
                choices=[('', 'همه')] + list(BankQuestionStatus.CHOICES),
                widget=forms.Select(attrs={'class': 'form-select'}))
            self.fields['visibility'] = forms.ChoiceField(
                required=False, label='اشتراک',
                choices=[('', 'همه')] + list(BankQuestionVisibility.CHOICES),
                widget=forms.Select(attrs={'class': 'form-select'}))
            self.fields['mine'] = forms.BooleanField(
                required=False, label='فقط سؤالات من',
                widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))


            
class BankQuestionForm(forms.ModelForm):
    grade = forms.ChoiceField(required=False, label='پایه تحصیلی',
        choices=Classroom.GRADE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_grade'}))
    book = forms.ModelChoiceField(required=False, label='درس',
        queryset=CurriculumBook.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_book'}))

    class Meta:
        model = BankQuestion
        fields = ['question_type', 'image', 'text', 'module', 'topic', 'difficulty',
                  'suggested_score', 'explanation', 'standard_answer', 'visibility']
        widgets = {
            'question_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_question_type'}),
            'image': forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'text': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'module': forms.Select(attrs={'class': 'form-select', 'id': 'id_module'}),
            'topic': forms.TextInput(attrs={'class': 'form-control'}),
            'difficulty': forms.Select(attrs={'class': 'form-select'}),
            'suggested_score': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.25', 'min': '0'}),
            'explanation': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'standard_answer': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'visibility': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['module'].queryset = (
            CurriculumModule.objects.filter(is_active=True).select_related('book'))
        if self.instance.pk:
            self.fields['question_type'].disabled = True
            if self.instance.module_id:
                self.fields['grade'].initial = self.instance.module.book.grade
                self.fields['book'].initial = self.instance.module.book_id
        if not (is_bank_manager(user) or is_bank_designer(user)):
            self.fields['visibility'].disabled = True
            self.fields['visibility'].initial = BankQuestionVisibility.PRIVATE


class QuestionOptionForm(forms.ModelForm):
    class Meta:
        model = QuestionOption
        fields = ['order', 'text', 'is_correct']
        widgets = {
            'order': forms.HiddenInput(),
            'text': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'متن گزینه'}),
            'is_correct': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class BaseOptionFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        count = 0
        correct = 0
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get('DELETE'):
                continue
            count += 1
            if form.cleaned_data.get('is_correct'):
                correct += 1
        if count != MCQ_OPTION_COUNT:
            raise forms.ValidationError(f'باید دقیقاً {MCQ_OPTION_COUNT} گزینه وارد شود.')
        if correct != 1:
            raise forms.ValidationError('باید دقیقاً یک گزینه صحیح انتخاب شود.')


OptionFormSet = inlineformset_factory(
    BankQuestion, QuestionOption, form=QuestionOptionForm,
    formset=BaseOptionFormSet, extra=0, max_num=MCQ_OPTION_COUNT,
    min_num=MCQ_OPTION_COUNT, validate_min=True, validate_max=True, can_delete=False,
)


class QuestionRubricForm(forms.ModelForm):
    class Meta:
        model = QuestionRubric
        fields = ['title', 'expected_concept', 'description', 'max_score', 'order']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'expected_concept': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'max_score': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.25', 'min': '0'}),
            'order': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
        }


RubricFormSet = inlineformset_factory(
    BankQuestion, QuestionRubric, form=QuestionRubricForm, extra=1, can_delete=True,
)