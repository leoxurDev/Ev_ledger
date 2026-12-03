from django.contrib import admin

from .models import ChargingSession, Tariff


@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "rate_per_kwh_inr", "is_default", "is_example")
    list_filter = ("is_default", "is_example")
    search_fields = ("name", "owner__username")


@admin.register(ChargingSession)
class ChargingSessionAdmin(admin.ModelAdmin):
    list_display = (
        "car",
        "owner",
        "charger_type",
        "charged_at",
        "start_percent",
        "end_percent",
        "kwh_added",
        "applied_rate_inr",
        "cost_inr",
    )
    list_filter = ("charger_type", "input_mode")
    search_fields = ("car__name", "owner__username", "notes")
