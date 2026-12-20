from django import forms


class GuestIdentityForm(forms.Form):
    first_name = forms.CharField(max_length=100, label='نام',
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'given-name'}))
    last_name = forms.CharField(max_length=100, label='نام خانوادگی',
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'family-name'}))
    class_name = forms.CharField(max_length=100, required=False, label='نام کلاس (اختیاری)',
        widget=forms.TextInput(attrs={'class': 'form-control'}))