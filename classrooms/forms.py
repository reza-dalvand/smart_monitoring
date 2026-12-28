from django import forms

from classrooms.models import Classroom


class ClassroomForm(forms.ModelForm):
    class Meta:
        model = Classroom
        fields = ("name", "description")
        labels = {"name": "نام کلاس", "description": "توضیحات"}
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher
        self.fields["name"].help_text = "هر نامی مجاز است؛ مانند A10، کلاس شبکه، گروه اول"

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        qs = Classroom.objects.filter(teacher=self.teacher, name=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("کلاسی با این نام قبلاً ساخته‌اید.")
        return name