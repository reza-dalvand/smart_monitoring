from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password

User = get_user_model()


class StudentRegistrationForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, required=True, label="نام")
    last_name = forms.CharField(max_length=150, required=True, label="نام خانوادگی")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name")
        labels = {"username": "نام کاربری"}
    # فیلد role عمداً وجود ندارد ⇒ دستکاری POST بی‌اثر است.


class TeacherForm(forms.ModelForm):
    password1 = forms.CharField(label="رمز عبور اولیه", widget=forms.PasswordInput, required=False)
    password2 = forms.CharField(label="تکرار رمز عبور", widget=forms.PasswordInput, required=False)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name")
        labels = {"username": "نام کاربری", "first_name": "نام", "last_name": "نام خانوادگی"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        if self.instance.pk is None:
            self.fields["password1"].required = True
            self.fields["password2"].required = True

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk is None:
            p1, p2 = cleaned.get("password1"), cleaned.get("password2")
            if p1 != p2:
                self.add_error("password2", "رمزهای عبور یکسان نیستند.")
            elif p1:
                validate_password(p1)
        return cleaned


class TeacherPasswordResetForm(forms.Form):
    new_password1 = forms.CharField(label="رمز عبور جدید", widget=forms.PasswordInput)
    new_password2 = forms.CharField(label="تکرار رمز عبور جدید", widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("new_password1"), cleaned.get("new_password2")
        if p1 != p2:
            self.add_error("new_password2", "رمزهای عبور یکسان نیستند.")
        elif p1:
            validate_password(p1)
        return cleaned