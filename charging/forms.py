"""Forms for tariffs and charging sessions with server-side validation."""

from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from garage.models import OwnedCar

from .calculations import (
    CalculationError,
    calculate_kwh_mode,
    calculate_percent_mode,
    validate_positive_rate,
)
from .models import ChargingSession, Tariff

IST = ZoneInfo("Asia/Kolkata")


class TariffForm(forms.ModelForm):
    """Create or edit a user-scoped tariff preset."""

    class Meta:
        model = Tariff
        fields = ("name", "rate_per_kwh_inr", "is_default")
        labels = {
            "name": "Tariff name",
            "rate_per_kwh_inr": "Rate (₹/kWh)",
            "is_default": "Make default tariff",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Home BESCOM"}),
            "rate_per_kwh_inr": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def __init__(self, *args, owner=None, **kwargs):
        self.owner = owner
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if not name:
            raise ValidationError("Tariff name is required.")
        if self.owner is not None:
            qs = Tariff.objects.filter(owner=self.owner, name__iexact=name)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError("You already have a tariff with this name.")
        return name

    def clean_rate_per_kwh_inr(self):
        rate = self.cleaned_data.get("rate_per_kwh_inr")
        if rate is None or rate <= Decimal("0"):
            raise ValidationError("Rate must be greater than ₹0.00/kWh.")
        return rate

    def save(self, commit=True):
        tariff = super().save(commit=False)
        if self.owner is not None:
            tariff.owner = self.owner
        if self.instance and self.instance.pk:
            # Once edited by the user, mark example flag False if desired or preserve; keep explicit edit working.
            pass
        if commit:
            tariff.save()
        return tariff


class ChargingSessionForm(forms.Form):
    """Server-validated charging session form supporting percent and kWh entry modes."""

    car = forms.ModelChoiceField(
        queryset=OwnedCar.objects.none(),
        label="Car",
        empty_label="Select a car",
    )
    charger_type = forms.ChoiceField(
        choices=ChargingSession.CHARGER_TYPE_CHOICES,
        label="Charger type",
        initial=ChargingSession.CHARGER_AC,
        widget=forms.RadioSelect,
    )
    charged_at = forms.DateTimeField(
        label="Date & time (IST)",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )
    input_mode = forms.ChoiceField(
        choices=ChargingSession.INPUT_MODE_CHOICES,
        label="Entry mode",
        initial=ChargingSession.MODE_PERCENT,
        widget=forms.RadioSelect,
    )
    start_percent = forms.DecimalField(
        required=False,
        max_digits=5,
        decimal_places=1,
        label="Start %",
        widget=forms.NumberInput(attrs={"step": "0.1", "min": "0", "max": "99.9", "placeholder": "e.g. 20.0"}),
    )
    end_percent = forms.DecimalField(
        required=False,
        max_digits=5,
        decimal_places=1,
        label="End %",
        widget=forms.NumberInput(attrs={"step": "0.1", "min": "0.1", "max": "100", "placeholder": "e.g. 80.0"}),
    )
    kwh_added = forms.DecimalField(
        required=False,
        max_digits=8,
        decimal_places=3,
        label="Energy added to battery (kWh)",
        widget=forms.NumberInput(attrs={"step": "0.001", "min": "0.001", "placeholder": "e.g. 12.000"}),
    )
    tariff = forms.ModelChoiceField(
        queryset=Tariff.objects.none(),
        required=False,
        label="Tariff preset",
        empty_label="— Choose preset or enter manual rate —",
    )
    manual_rate_inr = forms.DecimalField(
        required=False,
        max_digits=8,
        decimal_places=2,
        label="Manual rate override (₹/kWh)",
        widget=forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "placeholder": "Overrides preset if entered"}),
    )
    odometer_km = forms.IntegerField(
        required=False,
        min_value=0,
        label="Odometer (km, optional)",
        widget=forms.NumberInput(attrs={"min": "0", "step": "1", "placeholder": "Optional"}),
    )
    notes = forms.CharField(
        required=False,
        label="Notes (optional)",
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Charger location or session note"}),
    )

    def __init__(self, *args, owner, instance: ChargingSession | None = None, **kwargs):
        self.owner = owner
        self.instance = instance
        super().__init__(*args, **kwargs)

        user_cars = OwnedCar.objects.filter(owner=owner).order_by("name", "id")
        user_tariffs = Tariff.objects.filter(owner=owner).order_by("-is_default", "name", "id")
        self.fields["car"].queryset = user_cars
        self.fields["tariff"].queryset = user_tariffs

        if not self.is_bound:
            if instance is not None:
                dt_ist = instance.charged_at.astimezone(IST)
                self.initial.update(
                    {
                        "car": instance.car_id,
                        "charger_type": instance.charger_type,
                        "charged_at": dt_ist.strftime("%Y-%m-%dT%H:%M"),
                        "input_mode": instance.input_mode,
                        "start_percent": instance.start_percent,
                        "end_percent": instance.end_percent,
                        "kwh_added": instance.kwh_added,
                        "tariff": instance.tariff_id,
                        "odometer_km": instance.odometer_km,
                        "notes": instance.notes,
                    }
                )
                if instance.tariff is None or instance.applied_rate_inr != instance.tariff.rate_per_kwh_inr:
                    self.initial["manual_rate_inr"] = instance.applied_rate_inr
            else:
                now_ist = timezone.now().astimezone(IST)
                self.initial["charged_at"] = now_ist.strftime("%Y-%m-%dT%H:%M")
                default_tariff = user_tariffs.filter(is_default=True).first()
                if default_tariff:
                    self.initial["tariff"] = default_tariff.pk
                if user_cars.count() == 1:
                    self.initial.setdefault("car", user_cars.first().pk)

    def clean_car(self):
        car = self.cleaned_data.get("car")
        if car is None or car.owner_id != self.owner.id:
            raise ValidationError("Select a valid car from your garage.")
        return car

    def clean_tariff(self):
        tariff = self.cleaned_data.get("tariff")
        if tariff is not None and tariff.owner_id != self.owner.id:
            raise ValidationError("Select a valid tariff from your settings.")
        return tariff

    def clean_charged_at(self):
        dt = self.cleaned_data.get("charged_at")
        if dt is None:
            raise ValidationError("Enter a valid date and time.")
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, IST)
        else:
            dt = dt.astimezone(IST)

        max_allowed = timezone.now() + timedelta(minutes=5)
        if dt > max_allowed:
            raise ValidationError(
                "Session time cannot be more than 5 minutes in the future (IST)."
            )
        return dt

    def clean(self):
        cleaned = super().clean()
        car = cleaned.get("car")
        charged_at = cleaned.get("charged_at")
        input_mode = cleaned.get("input_mode")
        tariff = cleaned.get("tariff")
        manual_rate = cleaned.get("manual_rate_inr")

        # Resolve applied rate: manual override takes precedence over preset.
        applied_rate_raw = None
        tariff_fk = None
        tariff_snapshot = ""

        if manual_rate is not None:
            applied_rate_raw = manual_rate
            tariff_fk = None
            tariff_snapshot = "Manual rate"
        elif tariff is not None:
            applied_rate_raw = tariff.rate_per_kwh_inr
            tariff_fk = tariff
            tariff_snapshot = tariff.name
        else:
            self.add_error(
                "manual_rate_inr",
                "Select a tariff preset or enter a manual rate in ₹/kWh.",
            )
            return cleaned

        try:
            applied_rate = validate_positive_rate(applied_rate_raw)
        except CalculationError as exc:
            self.add_error("manual_rate_inr", exc.message)
            return cleaned

        if not car or not charged_at:
            return cleaned

        if input_mode == ChargingSession.MODE_PERCENT:
            start_pct = cleaned.get("start_percent")
            end_pct = cleaned.get("end_percent")
            missing = False
            if start_pct is None:
                self.add_error("start_percent", "Start % is required in percent mode.")
                missing = True
            if end_pct is None:
                self.add_error("end_percent", "End % is required in percent mode.")
                missing = True
            if missing:
                return cleaned

            try:
                calc = calculate_percent_mode(
                    start_percent=start_pct,
                    end_percent=end_pct,
                    capacity_kwh=car.usable_capacity_kwh,
                    rate_inr=applied_rate,
                )
            except CalculationError as exc:
                self.add_error(exc.field, exc.message)
                return cleaned

        elif input_mode == ChargingSession.MODE_KWH:
            kwh_added = cleaned.get("kwh_added")
            start_pct = cleaned.get("start_percent")
            if kwh_added is None:
                self.add_error("kwh_added", "Energy added (kWh) is required in kWh mode.")
                return cleaned

            prior_end_pct = None
            if start_pct is None:
                prior_qs = ChargingSession.objects.filter(owner=self.owner, car=car)
                if self.instance and self.instance.pk:
                    prior_qs = prior_qs.exclude(pk=self.instance.pk).filter(
                        Q(charged_at__lt=charged_at)
                        | Q(charged_at=charged_at, id__lt=self.instance.pk)
                    )
                else:
                    prior_qs = prior_qs.filter(charged_at__lte=charged_at)
                prior_session = prior_qs.order_by("-charged_at", "-id").first()
                if prior_session is not None:
                    prior_end_pct = prior_session.end_percent

            try:
                calc = calculate_kwh_mode(
                    kwh_added=kwh_added,
                    capacity_kwh=car.usable_capacity_kwh,
                    rate_inr=applied_rate,
                    start_percent=start_pct,
                    prior_end_percent=prior_end_pct,
                )
            except CalculationError as exc:
                self.add_error(exc.field, exc.message)
                return cleaned
        else:
            self.add_error("input_mode", "Choose either Percent or kWh mode.")
            return cleaned

        cleaned["calc_result"] = calc
        cleaned["resolved_tariff"] = tariff_fk
        cleaned["tariff_name_snapshot"] = tariff_snapshot
        return cleaned

    def save(self) -> ChargingSession:
        calc = self.cleaned_data["calc_result"]
        session = self.instance or ChargingSession(owner=self.owner)
        session.owner = self.owner
        session.car = self.cleaned_data["car"]
        session.charger_type = self.cleaned_data["charger_type"]
        session.charged_at = self.cleaned_data["charged_at"]
        session.input_mode = self.cleaned_data["input_mode"]
        session.start_percent = calc.start_percent
        session.end_percent = calc.end_percent
        session.kwh_added = calc.kwh_added
        session.tariff = self.cleaned_data["resolved_tariff"]
        session.tariff_name_snapshot = self.cleaned_data["tariff_name_snapshot"]
        session.applied_rate_inr = calc.applied_rate_inr
        session.cost_inr = calc.cost_inr
        session.odometer_km = self.cleaned_data.get("odometer_km")
        session.notes = (self.cleaned_data.get("notes") or "").strip()
        session.save()
        return session
