from django import forms
from django.utils import timezone

from attendance.models import AttendanceRequest, AttendanceSubmission
from classrooms.models import Classroom

DT_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]


class AttendanceRequestForm(forms.ModelForm):
    class Meta:
        model = AttendanceRequest
        fields = ("classroom", "title", "description", "starts_at", "ends_at", "is_active")
        labels = {"classroom": "کلاس", "title": "عنوان درخواست", "description": "توضیحات",
                  "starts_at": "شروع", "ends_at": "پایان", "is_active": "فعال"}
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["starts_at"].input_formats = DT_FORMATS
        self.fields["ends_at"].input_formats = DT_FORMATS
        self.fields["classroom"].queryset = Classroom.objects.filter(teacher=teacher, is_active=True)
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
        s, e = cleaned.get("starts_at"), cleaned.get("ends_at")
        if s and e and e <= s:
            self.add_error("ends_at", "پایان باید بعد از شروع باشد.")
        return cleaned


class VerdictForm(forms.Form):
    verdict = forms.ChoiceField(label="وضعیت حضور", choices=AttendanceSubmission.Verdict.choices)