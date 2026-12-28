from django import forms
from django.utils import timezone

from attendance.models import AttendanceRequest
from classrooms.models import Classroom
from examinations.models import Examination, Question

DT_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]
QUESTION_MODEL_FIELDS = ["order", "kind", "text", "image", "score", "expected_answer",
                         "rubric", "grading_notes", "allow_text", "allow_file"]


class ExaminationForm(forms.ModelForm):
    class Meta:
        model = Examination
        fields = ("classroom", "title", "description", "starts_at", "ends_at", "duration_minutes",
                  "total_score", "is_published", "max_attempts", "shuffle_questions",
                  "results_policy", "results_published", "show_correct_answers",
                  "require_attendance", "attendance_request")
        labels = {
            "classroom": "کلاس", "title": "عنوان آزمون", "description": "توضیحات",
            "starts_at": "تاریخ شروع", "ends_at": "تاریخ پایان", "duration_minutes": "زمان مجاز (دقیقه)",
            "total_score": "نمره کل", "is_published": "منتشرشده", "max_attempts": "تعداد دفعات مجاز",
            "shuffle_questions": "ترتیب تصادفی سؤال‌ها", "results_policy": "سیاست نمایش نتایج",
            "results_published": "انتشار دستی نتایج", "show_correct_answers": "نمایش پاسخ صحیح",
            "require_attendance": "الزام حضور قبل از شروع", "attendance_request": "درخواست حضور مرتبط",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["starts_at"].input_formats = DT_FORMATS
        self.fields["ends_at"].input_formats = DT_FORMATS
        self.fields["classroom"].queryset = Classroom.objects.filter(teacher=teacher, is_active=True)
        self.fields["attendance_request"].queryset = AttendanceRequest.objects.filter(classroom__teacher=teacher)
        self.fields["attendance_request"].required = False
        if self.instance.pk:
            self.fields["classroom"].disabled = True

    def _aware(self, dt):
        return timezone.make_aware(dt, timezone.get_current_timezone()) if dt and timezone.is_naive(dt) else dt

    def clean_starts_at(self):
        return self._aware(self.cleaned_data["starts_at"])

    def clean_ends_at(self):
        return self._aware(self.cleaned_data["ends_at"])

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("starts_at"), cleaned.get("ends_at")
        if start and end and end <= start:
            self.add_error("ends_at", "تاریخ پایان باید بعد از شروع باشد.")
        classroom = cleaned.get("classroom") or (self.instance.classroom if self.instance.pk else None)
        if cleaned.get("require_attendance"):
            req = cleaned.get("attendance_request")
            if not req:
                self.add_error("attendance_request", "برای الزام حضور، یک درخواست حضور انتخاب کنید.")
            elif classroom and req.classroom_id != classroom.id:
                self.add_error("attendance_request", "درخواست حضور باید متعلق به همین کلاس باشد.")
        return cleaned


class QuestionForm(forms.ModelForm):
    option_1 = forms.CharField(label="گزینه ۱", required=False)
    option_2 = forms.CharField(label="گزینه ۲", required=False)
    option_3 = forms.CharField(label="گزینه ۳", required=False)
    option_4 = forms.CharField(label="گزینه ۴", required=False)
    correct_option = forms.ChoiceField(label="گزینه صحیح", required=False,
                                       choices=[(i, str(i)) for i in range(1, 5)])

    class Meta:
        model = Question
        fields = ("order", "kind", "text", "image", "score", "expected_answer",
                  "rubric", "grading_notes", "allow_text", "allow_file")
        labels = {"order": "ترتیب", "kind": "نوع سؤال", "text": "صورت سؤال", "image": "تصویر سؤال",
                  "score": "بارم", "expected_answer": "پاسخ مورد انتظار", "rubric": "معیارهای تصحیح",
                  "grading_notes": "توضیحات تکمیلی تصحیح", "allow_text": "اجازه پاسخ متنی",
                  "allow_file": "اجازه فایل ضمیمه"}
        widgets = {"text": forms.Textarea(attrs={"rows": 3}),
                   "expected_answer": forms.Textarea(attrs={"rows": 3}),
                   "rubric": forms.Textarea(attrs={"rows": 2}),
                   "grading_notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, exam=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.exam = exam or (self.instance.examination if self.instance.pk else None)
        self.options = None
        if self.instance.pk and self.instance.kind == Question.Kind.MCQ:
            for opt in self.instance.options.all():
                self.fields[f"option_{opt.order}"].initial = opt.text
                if opt.is_correct:
                    self.fields["correct_option"].initial = str(opt.order)

    def clean_order(self):
        order = self.cleaned_data["order"]
        qs = Question.objects.filter(examination=self.exam, order=order)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("سؤالی با این ترتیب قبلاً ثبت شده.")
        return order

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("kind")
        if kind == Question.Kind.MCQ:
            texts = [cleaned.get(f"option_{i}", "").strip() for i in range(1, 5)]
            if not all(texts):
                raise forms.ValidationError("هر چهار گزینه باید پر شوند.")
            correct = cleaned.get("correct_option")
            if correct not in {"1", "2", "3", "4"}:
                raise forms.ValidationError("گزینه صحیح را مشخص کنید.")
            self.options = {1: texts[0], 2: texts[1], 3: texts[2], 4: texts[3], "correct": int(correct)}
        elif kind == Question.Kind.ESSAY:
            if not cleaned.get("expected_answer", "").strip():
                self.add_error("expected_answer", "پاسخ مورد انتظار را ثبت کنید.")
            if not cleaned.get("allow_text") and not cleaned.get("allow_file"):
                raise forms.ValidationError("حداقل یکی از پاسخ متنی یا فایل ضمیمه باید فعال باشد.")
        return cleaned

    def model_data(self):
        data = {k: self.cleaned_data[k] for k in QUESTION_MODEL_FIELDS if k in self.cleaned_data}
        if data.get("image") is False:
            data.pop("image")
        return data


class EssayGradeForm(forms.Form):
    score = forms.DecimalField(label="نمره", max_digits=5, decimal_places=2, min_value=0)
    feedback = forms.CharField(label="بازخورد", required=False, widget=forms.Textarea(attrs={"rows": 2}))