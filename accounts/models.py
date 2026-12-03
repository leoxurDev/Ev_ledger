"""Models for user preferences and application settings."""

from django.conf import settings
from django.db import models


class UserSettings(models.Model):
    """Per-user display, theme, and notification preferences."""

    THEME_SYSTEM = "system"
    THEME_LIGHT = "light"
    THEME_DARK = "dark"
    THEME_CHOICES = [
        (THEME_SYSTEM, "System default"),
        (THEME_LIGHT, "Light"),
        (THEME_DARK, "Dark"),
    ]

    MODE_AUTO = "auto"
    MODE_DASHBOARD = "dashboard"
    DISPLAY_MODE_CHOICES = [
        (MODE_AUTO, "Auto"),
        (MODE_DASHBOARD, "Dashboard (high-contrast)"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="app_settings",
    )
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default=THEME_SYSTEM)
    display_mode = models.CharField(
        max_length=12,
        choices=DISPLAY_MODE_CHOICES,
        default=MODE_AUTO,
    )
    push_enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "User settings"
        verbose_name_plural = "User settings"

    def __str__(self) -> str:
        return f"Settings for {self.user.username}"
