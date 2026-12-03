"""Views for authentication, user settings, and staff-only SQLite backup."""

import os
import sqlite3
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import connection
from django.http import FileResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from charging.forms import TariffForm
from charging.models import Tariff
from garage.models import OwnedCar
from notifications.models import PushSubscription

from .forms import LoginForm, PreferencesForm, SignupForm, StyledPasswordChangeForm
from .services import get_user_settings, initialize_new_user

IST = ZoneInfo("Asia/Kolkata")


class UserLoginView(LoginView):
    """Username/password login view."""

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


def signup_view(request):
    """Create a new user account, seed example tariffs, and log the user in."""
    if request.user.is_authenticated:
        return redirect("charging:dashboard")

    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            initialize_new_user(user)
            login(request, user)
            messages.success(
                request,
                "Account created. Three editable example tariffs were added to get you started.",
            )
            return redirect("charging:dashboard")
    else:
        form = SignupForm()

    return render(request, "accounts/signup.html", {"form": form})


@require_POST
def logout_view(request):
    """Log out the current user via POST only."""
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


@login_required
def settings_view(request):
    """Manage theme, display mode, push notifications, tariffs, export, and password."""
    user_settings = get_user_settings(request.user)
    pref_form = PreferencesForm(instance=user_settings)
    tariff_form = TariffForm(owner=request.user)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "preferences":
            pref_form = PreferencesForm(request.POST, instance=user_settings)
            if pref_form.is_valid():
                pref_form.save()
                messages.success(request, "Display and notification preferences updated.")
                return redirect("accounts:settings")
        elif action == "create_tariff":
            tariff_form = TariffForm(request.POST, owner=request.user)
            if tariff_form.is_valid():
                tariff_form.save()
                messages.success(request, "Tariff added.")
                return redirect("accounts:settings")

    tariffs = Tariff.objects.filter(owner=request.user).order_by("-is_default", "name")
    cars = OwnedCar.objects.filter(owner=request.user).order_by("name")
    subscriptions = PushSubscription.objects.filter(owner=request.user).order_by("-created_at")

    return render(
        request,
        "accounts/settings.html",
        {
            "pref_form": pref_form,
            "tariff_form": tariff_form,
            "tariffs": tariffs,
            "cars": cars,
            "subscriptions": subscriptions,
            "user_settings": user_settings,
        },
    )


@login_required
def password_change_view(request):
    """Allow an authenticated user to change their password."""
    if request.method == "POST":
        form = StyledPasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been updated.")
            return redirect("accounts:settings")
    else:
        form = StyledPasswordChangeForm(request.user)

    return render(request, "accounts/password_change.html", {"form": form})


class _CleanupTempFile:
    """File-like wrapper that deletes the temporary backup file when closed."""

    def __init__(self, path: str):
        self.path = path
        self._file = open(path, "rb")

    def read(self, size: int = -1):
        return self._file.read(size)

    def close(self):
        try:
            self._file.close()
        finally:
            if os.path.exists(self.path):
                os.unlink(self.path)

    def __getattr__(self, name):
        return getattr(self._file, name)


@login_required
def sqlite_backup_view(request):
    """Download a consistent point-in-time SQLite backup (staff users only)."""
    if not request.user.is_staff:
        return HttpResponseForbidden("Staff permission is required to download database backups.")

    fd, tmp_path = tempfile.mkstemp(prefix="evlog-backup-", suffix=".sqlite3")
    os.close(fd)

    try:
        db_name = str(connection.settings_dict.get("NAME", ""))
        dst_conn = sqlite3.connect(tmp_path)
        try:
            if (
                db_name
                and db_name != ":memory:"
                and "mode=memory" not in db_name
                and not db_name.startswith("file::memory:")
            ):
                src_conn = sqlite3.connect(f"file:{db_name}?mode=ro", uri=True, timeout=20)
                try:
                    src_conn.backup(dst_conn)
                finally:
                    src_conn.close()
            else:
                connection.ensure_connection()
                connection.connection.backup(dst_conn)
        finally:
            dst_conn.close()
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    timestamp = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
    filename = f"evlog-backup-{timestamp}.sqlite3"
    return FileResponse(
        _CleanupTempFile(tmp_path),
        as_attachment=True,
        filename=filename,
        content_type="application/vnd.sqlite3",
    )
