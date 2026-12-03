from django.contrib import admin

from .models import UserSettings


@admin.register(UserSettings)
class UserSettingsAdmin(admin.ModelAdmin):
    list_display = ("user", "theme", "display_mode", "push_enabled", "updated_at")
    search_fields = ("user__username",)
