"""Development-only command to populate realistic sample EVs and charging sessions."""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.services import initialize_new_user
from charging.calculations import calculate_percent_mode
from charging.models import ChargingSession, Tariff
from garage.models import CatalogueCar, CycleReadingImport, OwnedCar

User = get_user_model()


class Command(BaseCommand):
    help = "Development-only seed script creating a demo user, cars, tariffs, and sample sessions."

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            default="demo",
            help="Demo username (default: demo)",
        )
        parser.add_argument(
            "--password",
            default="DemoEvLog2026!",
            help="Demo password (min 10 chars, default: DemoEvLog2026!)",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "seed_demo is a development-only command and cannot run when DEBUG is False."
            )

        username = options["username"]
        password = options["password"]

        if not CatalogueCar.objects.exists():
            call_command("load_cars")

        user, created = User.objects.get_or_create(username=username)
        if created:
            user.set_password(password)
            user.save()
        initialize_new_user(user)

        home_tariff = Tariff.objects.filter(owner=user, name="Home").first()
        public_ac = Tariff.objects.filter(owner=user, name="Public AC").first()
        public_dc = Tariff.objects.filter(owner=user, name="Public DC").first()

        car1, _ = OwnedCar.objects.get_or_create(
            owner=user,
            name="City Nexon.ev",
            defaults={
                "usable_capacity_kwh": Decimal("40.00"),
                "max_ac_kw": Decimal("7.20"),
                "max_dc_kw": Decimal("30.00"),
            },
        )
        car2, _ = OwnedCar.objects.get_or_create(
            owner=user,
            name="Commuter Tiago.ev",
            defaults={
                "usable_capacity_kwh": Decimal("24.00"),
                "max_ac_kw": Decimal("3.30"),
            },
        )

        if not ChargingSession.objects.filter(owner=user).exists():
            now = timezone.now()
            sample_entries = [
                (car1, "AC", now - timedelta(days=95), 25, 85, home_tariff, "Home overnight charge"),
                (car1, "DC", now - timedelta(days=62), 18, 80, public_dc, "Highway fast charger"),
                (car1, "AC", now - timedelta(days=34), 30, 90, home_tariff, "Home AC top-up"),
                (car1, "DC", now - timedelta(days=12), 20, 75, public_dc, "Mall DC charger"),
                (car1, "DC", now - timedelta(days=6), 22, 80, public_dc, "Expressway DC"),
                (car1, "DC", now - timedelta(days=1), 15, 80, public_dc, "Third consecutive DC"),
                (car2, "AC", now - timedelta(days=40), 35, 95, home_tariff, "Home charge"),
                (car2, "AC", now - timedelta(days=14), 20, 80, public_ac, "Office AC point"),
                (car2, "AC", now - timedelta(days=2), 40, 90, home_tariff, "Weekly AC top-up"),
            ]
            for car, ctype, dt, start, end, tariff, note in sample_entries:
                calc = calculate_percent_mode(
                    start_percent=Decimal(start),
                    end_percent=Decimal(end),
                    capacity_kwh=car.usable_capacity_kwh,
                    rate_inr=tariff.rate_per_kwh_inr,
                )
                ChargingSession.objects.create(
                    owner=user,
                    car=car,
                    charger_type=ctype,
                    charged_at=dt,
                    input_mode=ChargingSession.MODE_PERCENT,
                    start_percent=calc.start_percent,
                    end_percent=calc.end_percent,
                    kwh_added=calc.kwh_added,
                    tariff=tariff,
                    tariff_name_snapshot=tariff.name,
                    applied_rate_inr=calc.applied_rate_inr,
                    cost_inr=calc.cost_inr,
                    notes=note,
                )

        if not CycleReadingImport.objects.filter(owner=user, car=car1).exists():
            CycleReadingImport.objects.create(
                owner=user,
                car=car1,
                cycle_count=Decimal("18.40"),
                column_name="cycle_count",
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data ready for user '{username}' (password: {password})."
            )
        )
