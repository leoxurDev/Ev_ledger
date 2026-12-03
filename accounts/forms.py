"""Forms for authentication, password management, and preferences."""

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm

from .models import UserSettings

User = get_user_model()


class SignupForm(UserCreationForm):
    """Username-and-password signup form enforcing Django password validators."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"autocomplete": "username", "placeholder": "Choose a username"}),
    )
    password1 = forms.CharField(
        label="Password",
        strip=False,
        help_text="Minimum 10 characters. Avoid common passwords or your username.",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Confirm password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = ("username",)


class LoginForm(AuthenticationForm):
    """Styled authentication form."""

    username = forms.CharField(
        widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}),
    )
    password = forms.CharField(
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class StyledPasswordChangeForm(PasswordChangeForm):
    """Password change form with autocomplete hints."""

    old_password = forms.CharField(
        label="Current password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    new_password1 = forms.CharField(
        label="New password",
        strip=False,
        help_text="Minimum 10 characters. Avoid common passwords or your username.",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    new_password2 = forms.CharField(
        label="Confirm new password",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )


class PreferencesForm(forms.ModelForm):
    """User preferences form for theme, display mode, and notification opt-in."""

    class Meta:
        model = UserSettings
        fields = ("theme", "display_mode", "push_enabled")
        labels = {
            "theme": "Theme",
            "display_mode": "Layout mode",
            "push_enabled": "Allow DC streak push reminders",
        }
