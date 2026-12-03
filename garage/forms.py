"""Forms for managing owned cars and manufacturer cycle-reading imports."""

from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError

from .models import CycleReadingImport, OwnedCar
from .services import parse_cycle_csv


class OwnedCarForm(forms.ModelForm):
    """Create or edit an owned EV with per-owner unique name enforcement."""

    class Meta:
        model = OwnedCar
        fields = ("name", "usable_capacity_kwh", "max_ac_kw", "max_dc_kw")
        labels = {
            "name": "Car name",
            "usable_capacity_kwh": "Usable battery capacity (kWh)",
            "max_ac_kw": "Max AC charging power (kW, optional)",
            "max_dc_kw": "Max DC charging power (kW, optional)",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Family Nexon.ev"}),
            "usable_capacity_kwh": forms.NumberInput(attrs={"step": "0.01", "min": "0.1"}),
            "max_ac_kw": forms.NumberInput(attrs={"step": "0.01", "min": "0.1", "placeholder": "Unknown"}),
            "max_dc_kw": forms.NumberInput(attrs={"step": "0.01", "min": "0.1", "placeholder": "Unknown"}),
        }

    def __init__(self, *args, owner=None, catalogue_car=None, **kwargs):
        self.owner = owner
        self.catalogue_car = catalogue_car
        super().__init__(*args, **kwargs)
        if catalogue_car is not None and not self.is_bound:
            self.initial.setdefault("name", str(catalogue_car))
            if catalogue_car.battery_capacity_kwh is not None:
                self.initial.setdefault("usable_capacity_kwh", catalogue_car.battery_capacity_kwh)
            if catalogue_car.max_ac_kw is not None:
                self.initial.setdefault("max_ac_kw", catalogue_car.max_ac_kw)
            if catalogue_car.max_dc_kw is not None:
                self.initial.setdefault("max_dc_kw", catalogue_car.max_dc_kw)

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise ValidationError("Please enter a name for this car.")
        if self.owner is not None:
            qs = OwnedCar.objects.filter(owner=self.owner, name__iexact=name)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError("You already have a car with this name in your garage.")
        return name

    def clean_usable_capacity_kwh(self):
        val = self.cleaned_data.get("usable_capacity_kwh")
        if val is None or val <= Decimal("0"):
            raise ValidationError("Usable battery capacity must be greater than 0 kWh.")
        return val

    def clean_max_ac_kw(self):
        val = self.cleaned_data.get("max_ac_kw")
        if val is not None and val <= Decimal("0"):
            raise ValidationError("Max AC power must be greater than 0 kW.")
        return val

    def clean_max_dc_kw(self):
        val = self.cleaned_data.get("max_dc_kw")
        if val is not None and val <= Decimal("0"):
            raise ValidationError("Max DC power must be greater than 0 kW.")
        return val

    def save(self, commit=True):
        car = super().save(commit=False)
        if self.owner is not None:
            car.owner = self.owner
        if self.catalogue_car is not None:
            car.catalogue_car = self.catalogue_car
            if (
                self.catalogue_car.battery_capacity_kwh is not None
                and car.usable_capacity_kwh != self.catalogue_car.battery_capacity_kwh
            ):
                car.capacity_overridden = True
        elif self.instance.pk and car.catalogue_car and car.catalogue_car.battery_capacity_kwh is not None:
            if car.usable_capacity_kwh != car.catalogue_car.battery_capacity_kwh:
                car.capacity_overridden = True
        if commit:
            car.save()
        return car


class CycleImportForm(forms.Form):
    """Manual CSV import form for manufacturer-reported battery cycle counts."""

    csv_file = forms.FileField(
        label="CSV file",
        help_text="Small UTF-8 CSV with a header row and one data row (max 64 KB).",
    )
    column_name = forms.CharField(
        label="Column heading",
        initial="cycle_count",
        max_length=80,
        help_text="Defaults to cycle_count.",
    )

    def clean(self):
        cleaned = super().clean()
        uploaded_file = cleaned.get("csv_file")
        column_name = cleaned.get("column_name", "cycle_count")
        if uploaded_file is not None:
            try:
                parsed_reading = parse_cycle_csv(uploaded_file, column_name=column_name)
            except ValidationError as exc:
                self.add_error("csv_file", exc)
            else:
                cleaned["parsed_reading"] = parsed_reading
                cleaned["column_name"] = column_name.strip()
        return cleaned

    def save(self, *, owner, car) -> CycleReadingImport:
        return CycleReadingImport.objects.create(
            owner=owner,
            car=car,
            cycle_count=self.cleaned_data["parsed_reading"],
            column_name=self.cleaned_data["column_name"],
        )
