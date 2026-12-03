"""Models for charging tariffs and EV charging sessions."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.db.models.functions import Lower

from garage.models import OwnedCar


class Tariff(models.Model):
    """Per-user electricity tariff preset in INR/kWh."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tariffs",
    )
    name = models.CharField(max_length=80)
    rate_per_kwh_inr = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    is_default = models.BooleanField(default=False)
    is_example = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "name", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "owner",
                name="unique_tariff_name_per_owner_ci",
            ),
            models.UniqueConstraint(
                fields=["owner"],
                condition=Q(is_default=True),
                name="unique_default_tariff_per_owner",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} (₹{self.rate_per_kwh_inr}/kWh)"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_default and self.owner_id is not None:
                Tariff.objects.filter(owner_id=self.owner_id, is_default=True).exclude(
                    pk=self.pk
                ).update(is_default=False)
            super().save(*args, **kwargs)


class ChargingSession(models.Model):
    """Recorded EV charging session scoped to an owner and car."""

    CHARGER_AC = "AC"
    CHARGER_DC = "DC"
    CHARGER_TYPE_CHOICES = [
        (CHARGER_AC, "AC"),
        (CHARGER_DC, "DC"),
    ]

    MODE_PERCENT = "percent"
    MODE_KWH = "kwh"
    INPUT_MODE_CHOICES = [
        (MODE_PERCENT, "Percent (%)"),
        (MODE_KWH, "Energy (kWh)"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="charging_sessions",
    )
    car = models.ForeignKey(
        OwnedCar,
        on_delete=models.CASCADE,
        related_name="sessions",
    )
    charger_type = models.CharField(max_length=2, choices=CHARGER_TYPE_CHOICES)
    charged_at = models.DateTimeField(db_index=True)
    input_mode = models.CharField(max_length=10, choices=INPUT_MODE_CHOICES)
    start_percent = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("0.0")), MaxValueValidator(Decimal("99.9"))],
    )
    end_percent = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("0.1")), MaxValueValidator(Decimal("100.0"))],
    )
    kwh_added = models.DecimalField(
        max_digits=8,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    tariff = models.ForeignKey(
        Tariff,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sessions",
    )
    tariff_name_snapshot = models.CharField(max_length=80, blank=True)
    applied_rate_inr = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    cost_inr = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    odometer_km = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-charged_at", "-id"]
        indexes = [
            models.Index(
                fields=["owner", "car", "-charged_at", "-id"],
                name="idx_session_owner_car_time",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.car.name} {self.charger_type} {self.kwh_added} kWh"
