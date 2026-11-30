"""Staff provisioning stays admin-only; public signup cannot assign elevated roles."""
from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError


class StaffCreationForm(forms.Form):
    username = forms.RegexField(
        regex=r'^[\w.@+-]+$',
        max_length=150,
        label='Username',
        widget=forms.TextInput(attrs={'autocomplete': 'off', 'placeholder': 'e.g. event_staff_01'}),
    )
    email = forms.EmailField(
        max_length=254,
        label='Work email',
        widget=forms.EmailInput(attrs={'autocomplete': 'off', 'placeholder': 'staff@example.com'}),
    )
    password1 = forms.CharField(
        label='Initial password',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text='Use a unique password. Share it privately, not through a public link.',
    )
    password2 = forms.CharField(
        label='Confirm initial password',
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('This username is already in use.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('This email is already associated with an account.')
        return email

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'Passwords do not match.')
        if p1:
            username = cleaned.get('username')
            email = cleaned.get('email')
            user = get_user_model()(username=username or '', email=email or '')
            try:
                password_validation.validate_password(p1, user=user)
            except ValidationError as exc:
                self.add_error('password1', exc)
        return cleaned

    def save(self):
        if not self.is_valid():
            raise ValueError('Staff form must be valid before saving.')
        User = get_user_model()
        return User.objects.create_user(
            username=self.cleaned_data['username'],
            email=self.cleaned_data['email'],
            password=self.cleaned_data['password1'],
            is_active=True,
            is_staff=True,
            is_superuser=False,
        )
