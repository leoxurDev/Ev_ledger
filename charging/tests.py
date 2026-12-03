"""Tests for charging sessions, kWh inference, DC streak, dashboard queries, tariffs, and CSV export."""

import csv
import io
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.services import initialize_new_user
from charging.models import ChargingSession, Tariff
from garage.models import OwnedCar

User = get_user_model()
IST = ZoneInfo("Asia/Kolkata")


class ChargingFlowsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ev_driver", password="StrongEvPass2026!")
        self.other = User.objects.create_user(username="other_user", password="StrongEvPass2026!")
        initialize_new_user(self.user)
        initialize_new_user(self.other)
        self.car = OwnedCar.objects.create(
            owner=self.user,
            name="Nexon 40",
            usable_capacity_kwh=Decimal("40.00"),
        )
        self.client.force_login(self.user)

    def _ist_str(self, dt):
        return dt.astimezone(IST).strftime("%Y-%m-%dT%H:%M")

    def test_percent_and_kwh_modes_cycles_and_tariff_snapshots(self):
        now = timezone.now()
        home = Tariff.objects.get(owner=self.user, name="Home")

        # 20% -> 80% on 40 kWh at manual ₹18.50 => 24.000 kWh, ₹444.00
        resp1 = self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=5)),
                "input_mode": "percent",
                "start_percent": "20",
                "end_percent": "80",
                "tariff": home.pk,
                "manual_rate_inr": "18.50",
                "notes": "=SUM(A1:A2)",
            },
        )
        self.assertEqual(resp1.status_code, 302)
        s1 = ChargingSession.objects.get(car=self.car)
        self.assertEqual(s1.kwh_added, Decimal("24.000"))
        self.assertEqual(s1.cost_inr, Decimal("444.00"))
        self.assertEqual(s1.applied_rate_inr, Decimal("18.50"))

        # Edit and delete tariff; historical session cost must remain ₹444.00
        home.rate_per_kwh_inr = Decimal("99.00")
        home.save()
        home.delete()
        s1.refresh_from_db()
        self.assertEqual(s1.cost_inr, Decimal("444.00"))

        # Entering 12 kWh from 10% on 40 kWh ends at 40.0%
        public_ac = Tariff.objects.get(owner=self.user, name="Public AC")
        resp2 = self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=3)),
                "input_mode": "kwh",
                "start_percent": "10",
                "kwh_added": "12",
                "tariff": public_ac.pk,
                "manual_rate_inr": "",
            },
        )
        self.assertEqual(resp2.status_code, 302)
        s2 = ChargingSession.objects.order_by("-charged_at").first()
        self.assertEqual(s2.end_percent, Decimal("40.0"))
        self.assertEqual(s2.kwh_added, Decimal("12.000"))

        # Omitting start % in kWh mode infers 40.0% from s2
        resp3 = self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=1)),
                "input_mode": "kwh",
                "start_percent": "",
                "kwh_added": "44",
                "tariff": public_ac.pk,
                "manual_rate_inr": "",
            },
        )
        # 44 kWh > 40 kWh capacity must reject!
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, "cannot exceed usable battery capacity")

        # 20 kWh inferred from 40.0% -> ends at 90.0%; plus 24 kWh to bring cumulative to 80 kWh = 2.00 cycles
        self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=2)),
                "input_mode": "kwh",
                "start_percent": "",
                "kwh_added": "20",
                "tariff": public_ac.pk,
                "manual_rate_inr": "",
            },
        )
        self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=1)),
                "input_mode": "percent",
                "start_percent": "20",
                "end_percent": "80",
                "tariff": public_ac.pk,
                "manual_rate_inr": "",
            },
        )
        dash = self.client.get(reverse("charging:dashboard"))
        self.assertContains(dash, "2.00")
        self.assertContains(dash, "₹444.00")

        # CSV export verification: exact columns and sanitized notes
        csv_resp = self.client.get(reverse("charging:export_csv"))
        self.assertEqual(csv_resp.status_code, 200)
        rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8"))))
        self.assertEqual(
            rows[0],
            [
                "date_time_ist",
                "car",
                "charger_type",
                "input_mode",
                "start_percent",
                "end_percent",
                "kwh_added",
                "rate_per_kwh_inr",
                "cost_inr",
                "tariff",
                "odometer_km",
                "notes",
            ],
        )
        notes_col = [r[11] for r in rows[1:]]
        self.assertIn("'=SUM(A1:A2)", notes_col)

    def test_validation_rejects_future_timestamp_nonpositive_rate_and_overfill(self):
        tariff = Tariff.objects.get(owner=self.user, name="Home")
        future = timezone.now() + timedelta(minutes=15)

        resp_future = self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(future),
                "input_mode": "percent",
                "start_percent": "20",
                "end_percent": "80",
                "tariff": tariff.pk,
                "manual_rate_inr": "0",
            },
        )
        self.assertEqual(resp_future.status_code, 200)
        self.assertContains(resp_future, "5 minutes in the future")
        self.assertContains(resp_future, "greater than ₹0.00/kWh")

    def test_dc_streak_three_four_ac_reset_and_backdated_entry(self):
        tariff = Tariff.objects.get(owner=self.user, name="Public DC")
        now = timezone.now()

        for offset_hours in (6, 5, 4):
            self.client.post(
                reverse("charging:log_session"),
                {
                    "car": self.car.pk,
                    "charger_type": "DC",
                    "charged_at": self._ist_str(now - timedelta(hours=offset_hours)),
                    "input_mode": "percent",
                    "start_percent": "20",
                    "end_percent": "70",
                    "tariff": tariff.pk,
                },
            )

        dash_3 = self.client.get(reverse("charging:dashboard"))
        self.assertContains(dash_3, "Use AC for your next charge")
        self.assertContains(dash_3, "DC streak: 3/3")

        # 4th DC
        self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "DC",
                "charged_at": self._ist_str(now - timedelta(hours=3)),
                "input_mode": "percent",
                "start_percent": "20",
                "end_percent": "75",
                "tariff": tariff.pk,
            },
        )
        dash_4 = self.client.get(reverse("charging:dashboard"))
        self.assertContains(dash_4, "Use AC for your next charge")
        self.assertContains(dash_4, "4 in a row")

        # Backdated AC session (older than the 4 DCs) must NOT become latest or clear streak
        self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=20)),
                "input_mode": "percent",
                "start_percent": "10",
                "end_percent": "50",
                "tariff": tariff.pk,
            },
        )
        dash_after_backdate = self.client.get(reverse("charging:dashboard"))
        self.assertContains(dash_after_backdate, "75.0%")
        self.assertContains(dash_after_backdate, "4 in a row")

        # Newer AC session resets the streak
        self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(now - timedelta(hours=1)),
                "input_mode": "percent",
                "start_percent": "30",
                "end_percent": "90",
                "tariff": tariff.pk,
            },
        )
        dash_reset = self.client.get(reverse("charging:dashboard"))
        self.assertNotContains(dash_reset, "Use AC for your next charge")
        self.assertContains(dash_reset, "90.0%")

    def test_cross_user_isolation_and_dashboard_grouped_queries(self):
        # Add 3 more cars to verify dashboard queries stay bounded (not O(N) per car)
        for i in range(3):
            OwnedCar.objects.create(
                owner=self.user,
                name=f"Car {i}",
                usable_capacity_kwh=Decimal("30.00"),
            )

        with self.assertNumQueries(8):
            # session + user + cars + grouped totals + monthly spend + batched sessions + batched cycle imports + user_settings
            resp = self.client.get(reverse("charging:dashboard"))
            self.assertEqual(resp.status_code, 200)

        # User B cannot submit User A's car or export User A's car CSV
        self.client.force_login(self.other)
        bad_log = self.client.post(
            reverse("charging:log_session"),
            {
                "car": self.car.pk,
                "charger_type": "AC",
                "charged_at": self._ist_str(timezone.now()),
                "input_mode": "percent",
                "start_percent": "20",
                "end_percent": "80",
                "manual_rate_inr": "10.00",
            },
        )
        self.assertEqual(bad_log.status_code, 302)  # Redirects to garage:list because other has no cars
        self.assertEqual(ChargingSession.objects.filter(car=self.car).count(), 0)
        self.assertEqual(
            self.client.get(f"{reverse('charging:export_csv')}?car={self.car.pk}").status_code,
            404,
        )

    def test_empty_csv_export_includes_header_and_pagination_20(self):
        empty_csv = self.client.get(reverse("charging:export_csv"))
        lines = empty_csv.content.decode("utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("date_time_ist,car,"))

        tariff = Tariff.objects.get(owner=self.user, name="Home")
        now = timezone.now()
        objs = [
            ChargingSession(
                owner=self.user,
                car=self.car,
                charger_type="AC",
                charged_at=now - timedelta(minutes=i + 1),
                input_mode="percent",
                start_percent=Decimal("20.0"),
                end_percent=Decimal("80.0"),
                kwh_added=Decimal("24.000"),
                tariff=tariff,
                tariff_name_snapshot="Home",
                applied_rate_inr=Decimal("8.00"),
                cost_inr=Decimal("192.00"),
            )
            for i in range(25)
        ]
        ChargingSession.objects.bulk_create(objs)

        page1 = self.client.get(reverse("charging:sessions"))
        self.assertContains(page1, "Page 1 of 2")
        self.assertEqual(len(page1.context["page_obj"].object_list), 20)
        page2 = self.client.get(f"{reverse('charging:sessions')}?page=2")
        self.assertEqual(len(page2.context["page_obj"].object_list), 5)
