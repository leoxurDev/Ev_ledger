"""Tests for EV catalogue, garage ownership, and manufacturer cycle CSV imports."""

import json
import tempfile
from decimal import Decimal
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.services import initialize_new_user
from charging.calculations import calculate_percent_mode
from charging.models import ChargingSession, Tariff
from garage.models import CatalogueCar, CycleReadingImport, OwnedCar

User = get_user_model()


class GarageAndCatalogueTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username="user_a", password="StrongEvPass2026!")
        self.user_b = User.objects.create_user(username="user_b", password="StrongEvPass2026!")
        initialize_new_user(self.user_a)
        initialize_new_user(self.user_b)

    def test_load_cars_is_idempotent_and_preserves_custom_reference_metadata(self):
        call_command("load_cars")
        first_count = CatalogueCar.objects.count()
        self.assertGreater(first_count, 0)
        call_command("load_cars")
        self.assertEqual(CatalogueCar.objects.count(), first_count)

        sample_ref = [
            {
                "brand": "TestBrand",
                "model": "TestEV",
                "variant": "Prime",
                "category": "SUV",
                "battery_capacity_kwh": "45.5",
                "capacity_basis": "usable",
                "max_ac_kw": "7.2",
                "max_dc_kw": "50",
                "claimed_range_km": 420,
                "test_standard": "ARAI",
                "source_url": "https://example.com/spec",
                "verification_status": "verified",
                "verified_date": "2026-01-15",
                "notes": "Verified spec",
            }
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fp:
            json.dump(sample_ref, fp)
            tmp_path = fp.name

        try:
            call_command("load_cars", file=tmp_path)
            car = CatalogueCar.objects.get(brand="TestBrand", model="TestEV", variant="Prime")
            self.assertEqual(car.capacity_basis, CatalogueCar.BASIS_USABLE)
            self.assertEqual(car.battery_capacity_kwh, Decimal("45.50"))
            self.assertEqual(car.claimed_range_km, 420)
            self.assertEqual(car.test_standard, "ARAI")
            self.assertFalse(car.is_starter)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_copy_catalogue_car_override_and_custom_car_and_uniqueness(self):
        call_command("load_cars")
        cat_car = CatalogueCar.objects.filter(brand="Tata").first()
        self.client.force_login(self.user_a)

        resp = self.client.post(
            reverse("garage:copy_catalogue", args=[cat_car.pk]),
            {
                "name": "My Tata EV",
                "usable_capacity_kwh": "40.00",
                "max_ac_kw": "7.2",
                "max_dc_kw": "30",
            },
        )
        self.assertEqual(resp.status_code, 302)
        owned = OwnedCar.objects.get(owner=self.user_a, name="My Tata EV")
        self.assertEqual(owned.usable_capacity_kwh, Decimal("40.00"))
        self.assertTrue(owned.capacity_overridden)

        # Duplicate name for same user (case-insensitive) fails
        dup = self.client.post(
            reverse("garage:add_custom"),
            {"name": "my tata ev", "usable_capacity_kwh": "30.00"},
        )
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, "already have a car with this name")

        # Another user can use the same car name
        self.client.force_login(self.user_b)
        other = self.client.post(
            reverse("garage:add_custom"),
            {"name": "My Tata EV", "usable_capacity_kwh": "30.00"},
        )
        self.assertEqual(other.status_code, 302)
        self.assertTrue(OwnedCar.objects.filter(owner=self.user_b, name="My Tata EV").exists())

    def test_cross_user_isolation_and_delete_warning(self):
        car_a = OwnedCar.objects.create(
            owner=self.user_a,
            name="Alpha EV",
            usable_capacity_kwh=Decimal("40.00"),
        )
        tariff_a = Tariff.objects.filter(owner=self.user_a).first()
        calc = calculate_percent_mode(
            start_percent=Decimal("20"),
            end_percent=Decimal("80"),
            capacity_kwh=car_a.usable_capacity_kwh,
            rate_inr=tariff_a.rate_per_kwh_inr,
        )
        from django.utils import timezone

        ChargingSession.objects.create(
            owner=self.user_a,
            car=car_a,
            charger_type="AC",
            charged_at=timezone.now(),
            input_mode="percent",
            start_percent=calc.start_percent,
            end_percent=calc.end_percent,
            kwh_added=calc.kwh_added,
            tariff=tariff_a,
            tariff_name_snapshot=tariff_a.name,
            applied_rate_inr=calc.applied_rate_inr,
            cost_inr=calc.cost_inr,
        )

        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(reverse("garage:car_detail", args=[car_a.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("garage:car_edit", args=[car_a.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("garage:car_delete", args=[car_a.pk])).status_code, 404)

        self.client.force_login(self.user_a)
        del_page = self.client.get(reverse("garage:car_delete", args=[car_a.pk]))
        self.assertContains(del_page, "1 charging session")
        self.client.post(reverse("garage:car_delete", args=[car_a.pk]))
        self.assertFalse(OwnedCar.objects.filter(pk=car_a.pk).exists())
        self.assertEqual(ChargingSession.objects.filter(owner=self.user_a).count(), 0)

    def test_cycle_csv_import_and_malformed_replacement_preservation(self):
        car = OwnedCar.objects.create(
            owner=self.user_a,
            name="Cycle Car",
            usable_capacity_kwh=Decimal("40.00"),
        )
        tariff = Tariff.objects.filter(owner=self.user_a).first()
        from django.utils import timezone

        ChargingSession.objects.create(
            owner=self.user_a,
            car=car,
            charger_type="AC",
            charged_at=timezone.now(),
            input_mode="percent",
            start_percent=Decimal("0.0"),
            end_percent=Decimal("100.0"),
            kwh_added=Decimal("40.000"),
            tariff=tariff,
            tariff_name_snapshot=tariff.name,
            applied_rate_inr=Decimal("10.00"),
            cost_inr=Decimal("400.00"),
        )

        self.client.force_login(self.user_a)
        valid_csv = SimpleUploadedFile("cycles.csv", b"cycle_count\n127.50\n", content_type="text/csv")
        resp = self.client.post(
            reverse("garage:car_detail", args=[car.pk]),
            {"action": "import_cycle", "column_name": "cycle_count", "csv_file": valid_csv},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "127.50")
        self.assertEqual(ChargingSession.objects.filter(car=car).count(), 1)
        self.assertEqual(car.latest_cycle_import.cycle_count, Decimal("127.50"))

        # Malformed replacements preserve 127.50
        bad_payloads = [
            b"cycle_count\n-5\n",
            b"cycle_count\nNaN\n",
            b"wrong_col\n140.00\n",
            b"cycle_count\n130\n131\n",
            b"\xff\xfe\x00",
        ]
        for payload in bad_payloads:
            bad_csv = SimpleUploadedFile("bad.csv", payload, content_type="text/csv")
            bad_resp = self.client.post(
                reverse("garage:car_detail", args=[car.pk]),
                {"action": "import_cycle", "column_name": "cycle_count", "csv_file": bad_csv},
            )
            self.assertEqual(bad_resp.status_code, 200)
            self.assertEqual(car.latest_cycle_import.cycle_count, Decimal("127.50"))

        self.assertEqual(CycleReadingImport.objects.filter(car=car).count(), 1)
