"""URL patterns for accounts and settings."""

from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.UserLoginView.as_view(), name="login"),
    path("signup/", views.signup_view, name="signup"),
    path("logout/", views.logout_view, name="logout"),
    path("password-change/", views.password_change_view, name="password_change"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/backup/", views.sqlite_backup_view, name="sqlite_backup"),
]
