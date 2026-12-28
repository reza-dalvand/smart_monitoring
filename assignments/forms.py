from django import forms
from django.utils import timezone

from assignments.models import Assignment
from attendance.models import AttendanceRequest
from classrooms.models import Classroom

DT_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]


class AssignmentForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ("classroom", "title", "description", "published_at", "due_at", "total_score",
                  "allow_files", "allow_text", "allow_resubmission",
                  "require_attendance", "attendance_request", "is_active")
        labels = {
            "classroom": "کلاس", "title": "عنوان", "description": "توضیحات",
            "published_at": "تاریخ انتشار", "due_at": "مهلت ارسال", "total_score": "نمره کل",
            "allow_files": "اجازه ارسال فایل", "allow_text": "اجازه ارسال متن",
            "allow_resubmission": "اجازه ارسال مجدد", "require_attendance": "الزام حضور قبل از ارسال",
            "attendance_request": "درخواست حضور مرتبط", "is_active": "فعال",
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "due_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        self.fields["published_at"].input_formats = DT_FORMATS
        self.fields["due_at"].input_formats = DT_FORMATS
        self.fields["classroom"].queryset = Classroom.objects.filter(teacher=teacher, is_active=True)
        self.fields["attendance_request"].queryset = AttendanceRequest.objects.filter(classroom__teacher=teacher)
        self.fields["attendance_request"].required = False
        if self.instance.pk:
            self.fields["classroom"].disabled = True

    def _aware(self, dt):
        if dt and timezone.is_naive(dt):
            return timezone.make_aware(dt, timezone.get_current_timezone())
        return dt

    def clean_published_at(self):
        return self._aware(self.cleaned_data["published_at"])

    def clean_due_at(self):
        return self._aware(self.cleaned_data["due_at"])

    def clean(self):
        cleaned = super().clean()
        pub, due = cleaned.get("published_at"), cleaned.get("due_at")
        if pub and due and due <= pub:
            self.add_error("due_at", "مهلت ارسال باید بعد از تاریخ انتشار باشد.")
        if not cleaned.get("allow_files") and not cleaned.get("allow_text"):
            raise forms.ValidationError("حداقل یکی از «ارسال فایل» یا «ارسال متن» باید فعال باشد.")
        classroom = cleaned.get("classroom") or (self.instance.classroom if self.instance.pk else None)
        if cleaned.get("require_attendance"):
            req = cleaned.get("attendance_request")
            if not req:
                self.add_error("attendance_request", "برای الزام حضور، یک درخواست حضور انتخاب کنید.")
            elif classroom and req.classroom_id != classroom.id:
                self.add_error("attendance_request", "درخواست حضور باید متعلق به همین کلاس باشد.")
        return cleaned


class SubmissionForm(forms.Form):
    text = forms.CharField(label="توضیحات", required=False, widget=forms.Textarea(attrs={"rows": 4}))


class GradeForm(forms.Form):
    score = forms.DecimalField(label="نمره", max_digits=5, decimal_places=2, min_value=0)
    feedback = forms.CharField(label="بازخورد آموزشی", required=False,
                               widget=forms.Textarea(attrs={"rows": 3}))