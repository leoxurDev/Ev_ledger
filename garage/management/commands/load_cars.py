"""Idempotent loader for the Indian EV catalogue."""

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from garage.models import CatalogueCar


def _to_decimal(value):
    if value is None or value == "":
        return None
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() and d > 0 else None


def _to_int(value):
    if value is None or value == "":
        return None
    try:
        num = int(str(value).strip())
    except (ValueError, TypeError):
        return None
    return num if num >= 0 else None


def _to_date(value):
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


class Command(BaseCommand):
    help = "Load or update Indian EV catalogue entries idempotently by brand/model/variant."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            type=str,
            default="",
            help="Optional path to a JSON catalogue file. Defaults to indian_evs.json if present, else starter catalogue.",
        )

    def handle(self, *args, **options):
        explicit_file = (options.get("file") or "").strip()
        is_starter = False

        if explicit_file:
            source_path = Path(explicit_file)
            if not source_path.exists():
                raise CommandError(f"Catalogue file not found: {source_path}")
        elif Path(settings.CATALOGUE_REFERENCE_PATH).exists():
            source_path = Path(settings.CATALOGUE_REFERENCE_PATH)
        else:
            source_path = Path(settings.CATALOGUE_STARTER_PATH)
            is_starter = True
            self.stdout.write(
                self.style.WARNING(
                    f"Reference catalogue '{settings.CATALOGUE_REFERENCE_PATH.name}' was not found. "
                    f"Loading clearly labelled starter catalogue from '{source_path}'."
                )
            )

        try:
            payload = json.loads(source_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise CommandError(f"Failed to read catalogue JSON from {source_path}: {exc}") from exc

        if isinstance(payload, dict):
            entries = payload.get("entries") or payload.get("cars") or payload.get("vehicles") or []
            if payload.get("catalogue_type") == "starter":
                is_starter = True
        elif isinstance(payload, list):
            entries = payload
        else:
            raise CommandError("Catalogue JSON must be a list of vehicles or an object containing 'entries'.")

        created_count = 0
        updated_count = 0

        for item in entries:
            brand = str(item.get("brand") or item.get("make") or "").strip()
            model = str(item.get("model") or "").strip()
            variant = str(item.get("variant") or "").strip()
            if not brand or not model:
                continue

            raw_basis = str(item.get("capacity_basis") or CatalogueCar.BASIS_GROSS).strip().lower()
            capacity_basis = (
                CatalogueCar.BASIS_USABLE
                if raw_basis == CatalogueCar.BASIS_USABLE
                else CatalogueCar.BASIS_GROSS
            )

            defaults = {
                "category": str(item.get("category") or item.get("body_type") or "").strip(),
                "battery_capacity_kwh": _to_decimal(
                    item.get("battery_capacity_kwh")
                    if item.get("battery_capacity_kwh") is not None
                    else item.get("capacity_kwh", item.get("battery_kwh"))
                ),
                "capacity_basis": capacity_basis,
                "max_ac_kw": _to_decimal(item.get("max_ac_kw")),
                "max_dc_kw": _to_decimal(item.get("max_dc_kw")),
                "claimed_range_km": _to_int(
                    item.get("claimed_range_km")
                    if item.get("claimed_range_km") is not None
                    else item.get("range_km")
                ),
                "test_standard": str(
                    item.get("test_standard") or item.get("range_standard") or ""
                ).strip(),
                "source_url": str(item.get("source_url") or "").strip(),
                "verification_status": str(item.get("verification_status") or "").strip(),
                "verified_date": _to_date(
                    item.get("verified_date") or item.get("verification_date")
                ),
                "notes": str(item.get("notes") or "").strip(),
                "is_starter": is_starter,
            }

            _, created = CatalogueCar.objects.update_or_create(
                brand=brand,
                model=model,
                variant=variant,
                defaults=defaults,
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Catalogue sync complete from {source_path.name}: "
                f"{created_count} created, {updated_count} updated "
                f"(total in DB: {CatalogueCar.objects.count()})."
            )
        )
