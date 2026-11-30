from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db.models import Q


class AttendeeSignUpForm(UserCreationForm):
    email = forms.EmailField(
        label="Email address",
        max_length=254,
        widget=forms.EmailInput(attrs={
            "class": "form-input", "autocomplete": "email",
            "placeholder": "you@example.com",
        }),
    )

    class Meta:
        model = get_user_model()
        fields = ("email",)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        User = get_user_model()
        if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = self.cleaned_data["email"]
        user.email = self.cleaned_data["email"]
        # Public registration never grants staff or admin permissions.
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


class AttendeeLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Email address",
        widget=forms.TextInput(attrs={
            "class": "form-input", "autocomplete": "username",
        }),
    )

    def clean(self):
        # Email is the attendee username; accept any capitalization.
        username = self.cleaned_data.get("username", "")
        self.cleaned_data["username"] = username.strip().lower()
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.is_staff or user.is_superuser:
            raise forms.ValidationError(
                "Use the staff or administrator login for this account.",
                code="not_attendee",
            )


class TicketClaimForm(forms.Form):
    ticket_code = forms.CharField(
        label="Ticket reference", max_length=40,
        widget=forms.TextInput(attrs={
            "class":"form-input", "placeholder":"EP-...",
            "autocomplete":"off", "spellcheck":"false",
        }),
    )

    def clean_ticket_code(self):
        import re
        code = self.cleaned_data["ticket_code"].strip().upper()
        if not re.fullmatch(r"EP-[0-9A-F]{32}", code):
            raise forms.ValidationError("Enter a valid EntryPass ticket reference.")
        return code
