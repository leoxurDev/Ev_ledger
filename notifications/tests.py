"""Tests for PWA endpoints, VAPID command, push validation, and resilient push delivery."""

import io
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pywebpush import WebPushException

from accounts.services import initialize_new_user
from charging.models import ChargingSession, Tariff
from garage.models import OwnedCar
from notifications.models import PushSubscription
from notifications.services import validate_push_endpoint

User = get_user_model()
IST = ZoneInfo("Asia/Kolkata")


class NotificationsAndPWATests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pwa_user", password="StrongEvPass2026!")
        initialize_new_user(self.user)
        self.car = OwnedCar.objects.create(
            owner=self.user,
            name="PWA Car",
            usable_capacity_kwh=Decimal("40.00"),
        )

    def test_manifest_sw_and_offline_endpoints(self):
        manifest = self.client.get(reverse("notifications:manifest"))
        self.assertEqual(manifest.status_code, 200)
        data = json.loads(manifest.content.decode("utf-8"))
        purposes = [icon.get("purpose") for icon in data["icons"]]
        sizes = [icon.get("sizes") for icon in data["icons"]]
        self.assertIn("192x192", sizes)
        self.assertIn("512x512", sizes)
        self.assertIn("maskable", purposes)

        sw = self.client.get(reverse("notifications:service_worker"))
        self.assertEqual(sw.status_code, 200)
        self.assertEqual(sw["Service-Worker-Allowed"], "/")
        self.assertIn("OFFLINE_URL", sw.content.decode("utf-8"))

        offline = self.client.get(reverse("notifications:offline"))
        self.assertEqual(offline.status_code, 200)
        self.assertContains(offline, "Offline charge entry is not supported")

    def test_generate_vapid_keys_command(self):
        out = io.StringIO()
        call_command("generate_vapid_keys", stdout=out)
        text = out.getvalue()
        self.assertIn("VAPID_PUBLIC_KEY=", text)
        self.assertIn("VAPID_PRIVATE_KEY=", text)

    def test_push_endpoint_validation(self):
        valid = validate_push_endpoint("https://fcm.googleapis.com/fcm/send/abc123")
        self.assertTrue(valid.startswith("https://"))

        for bad in (
            "http://fcm.googleapis.com/fcm/send/abc",
            "https://localhost/push",
            "https://evil.example.com/push",
            "https://user:pass@fcm.googleapis.com/fcm/send/abc",
        ):
            with self.assertRaises(ValidationError):
                validate_push_endpoint(bad)

    @override_settings(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv")
    @patch("notifications.services.webpush")
    def test_simulated_push_failure_never_loses_session_and_removes_expired_sub(self, mock_webpush):
        class FakeResp:
            status_code = 410

        mock_webpush.side_effect = WebPushException("Gone", response=FakeResp())

        self.client.force_login(self.user)
        sub_resp = self.client.post(
            reverse("notifications:subscribe"),
            data=json.dumps(
                {
                    "endpoint": "https://fcm.googleapis.com/fcm/send/test-sub-1",
                    "keys": {"p256dh": "key1", "auth": "auth1"},
                    "device_label": "Test Chrome",
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(sub_resp.status_code, 201)
        self.assertEqual(PushSubscription.objects.filter(owner=self.user).count(), 1)

        tariff = Tariff.objects.get(owner=self.user, name="Public DC")
        now = timezone.now()
        for hours_ago in (3, 2, 1):
            dt_str = (now - timedelta(hours=hours_ago)).astimezone(IST).strftime("%Y-%m-%dT%H:%M")
            save_resp = self.client.post(
                reverse("charging:log_session"),
                {
                    "car": self.car.pk,
                    "charger_type": "DC",
                    "charged_at": dt_str,
                    "input_mode": "percent",
                    "start_percent": "20",
                    "end_percent": "70",
                    "tariff": tariff.pk,
                },
            )
            self.assertEqual(save_resp.status_code, 302)

        # All 3 sessions saved despite simulated 410 push failure, and expired sub was cleaned up
        self.assertEqual(ChargingSession.objects.filter(car=self.car).count(), 3)
        self.assertEqual(PushSubscription.objects.filter(owner=self.user).count(), 0)
        self.assertEqual(mock_webpush.call_count, 1)
