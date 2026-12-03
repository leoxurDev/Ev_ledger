"""Models for the Indian EV catalogue, owned cars, and cycle-reading imports."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower


class CatalogueCar(models.Model):
    """Reference or starter catalogue entry for an Indian EV variant."""

    BASIS_USABLE = "usable"
    BASIS_GROSS = "gross"
    CAPACITY_BASIS_CHOICES = [
        (BASIS_USABLE, "Usable"),
        (BASIS_GROSS, "Gross"),
    ]

    brand = models.CharField(max_length=80)
    model = models.CharField(max_length=100)
    variant = models.CharField(max_length=120)
    category = models.CharField(max_length=80, blank=True)
    battery_capacity_kwh = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    capacity_basis = models.CharField(
        max_length=10,
        choices=CAPACITY_BASIS_CHOICES,
        default=BASIS_GROSS,
    )
    max_ac_kw = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.10"))],
    )
    max_dc_kw = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.10"))],
    )
    claimed_range_km = models.PositiveIntegerField(null=True, blank=True)
    test_standard = models.CharField(max_length=40, blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    verification_status = models.CharField(max_length=60, blank=True)
    verified_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_starter = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["brand", "model", "variant"]
        constraints = [
            models.UniqueConstraint(
                fields=["brand", "model", "variant"],
                name="unique_catalogue_brand_model_variant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.brand} {self.model} {self.variant}".strip()

    @property
    def has_confirmed_usable_capacity(self) -> bool:
        return self.battery_capacity_kwh is not None and self.capacity_basis == self.BASIS_USABLE


class OwnedCar(models.Model):
    """A vehicle owned by a user."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cars",
    )
    catalogue_car = models.ForeignKey(
        CatalogueCar,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_cars",
    )
    name = models.CharField(max_length=120)
    usable_capacity_kwh = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.10"))],
    )
    max_ac_kw = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.10"))],
    )
    max_dc_kw = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.10"))],
    )
    capacity_overridden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "owner",
                name="unique_car_name_per_owner_ci",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def latest_cycle_import(self):
        return self.cycle_imports.order_by("-imported_at", "-id").first()


class CycleReadingImport(models.Model):
    """Manual CSV import of manufacturer-reported battery cycle count for a car."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cycle_imports",
    )
    car = models.ForeignKey(
        OwnedCar,
        on_delete=models.CASCADE,
        related_name="cycle_imports",
    )
    cycle_count = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    column_name = models.CharField(max_length=80, default="cycle_count")
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-imported_at", "-id"]

    def __str__(self) -> str:
        return f"{self.car.name}: {self.cycle_count} cycles"
