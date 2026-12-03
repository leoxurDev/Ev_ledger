"""Tests for accounts, auth, password rules, example tariffs, and staff-only SQLite backup."""

import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from charging.models import Tariff

User = get_user_model()


class AccountsAndSecurityTests(TestCase):
    def test_signup_requires_10_char_password_and_seeds_example_tariffs(self):
        resp = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "ananya",
                "password1": "short99",
                "password2": "short99",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="ananya").exists())

        resp = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "ananya",
                "password1": "StrongEvPass2026!",
                "password2": "StrongEvPass2026!",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Add your first car")
        self.assertIn("private", resp["Cache-Control"])
        self.assertIn("no-store", resp["Cache-Control"])

        user = User.objects.get(username="ananya")
        tariffs = {t.name: t for t in Tariff.objects.filter(owner=user)}
        self.assertEqual(len(tariffs), 3)
        self.assertEqual(tariffs["Home"].rate_per_kwh_inr, Decimal("8.00"))
        self.assertTrue(tariffs["Home"].is_default)
        self.assertEqual(tariffs["Public AC"].rate_per_kwh_inr, Decimal("18.00"))
        self.assertFalse(tariffs["Public AC"].is_default)
        self.assertEqual(tariffs["Public DC"].rate_per_kwh_inr, Decimal("24.00"))
        self.assertFalse(tariffs["Public DC"].is_default)

    def test_private_pages_require_auth_and_logout_is_post_only(self):
        self.assertRedirects(
            self.client.get(reverse("charging:dashboard")),
            f"{reverse('accounts:login')}?next={reverse('charging:dashboard')}",
        )
        user = User.objects.create_user(username="rohit", password="StrongEvPass2026!")
        self.client.force_login(user)

        get_logout = self.client.get(reverse("accounts:logout"))
        self.assertEqual(get_logout.status_code, 405)

        post_logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(post_logout, reverse("accounts:login"))

    def test_production_missing_secret_key_fails_clearly(self):
        env = os.environ.copy()
        env["DEBUG"] = "False"
        env["SECRET_KEY"] = ""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import os; os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; "
                "import django; django.setup()",
            ],
            cwd=str(Path(settings.BASE_DIR)),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("SECRET_KEY", proc.stderr)


class StaffBackupTests(TransactionTestCase):
    def test_staff_only_sqlite_backup(self):
        regular = User.objects.create_user(username="driver", password="StrongEvPass2026!")
        staff = User.objects.create_user(
            username="admin_staff",
            password="StrongEvPass2026!",
            is_staff=True,
        )

        self.client.force_login(regular)
        forbidden = self.client.get(reverse("accounts:sqlite_backup"))
        self.assertEqual(forbidden.status_code, 403)

        self.client.force_login(staff)
        resp = self.client.get(reverse("accounts:sqlite_backup"))
        self.assertEqual(resp.status_code, 200)
        content = b"".join(resp.streaming_content)
        self.assertTrue(content.startswith(b"SQLite format 3\x00"))
        resp.close()
