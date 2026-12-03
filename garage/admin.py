from django.contrib import admin

from .models import CatalogueCar, CycleReadingImport, OwnedCar


@admin.register(CatalogueCar)
class CatalogueCarAdmin(admin.ModelAdmin):
    list_display = (
        "brand",
        "model",
        "variant",
        "category",
        "battery_capacity_kwh",
        "capacity_basis",
        "verification_status",
        "is_starter",
    )
    list_filter = ("brand", "capacity_basis", "is_starter")
    search_fields = ("brand", "model", "variant")


@admin.register(OwnedCar)
class OwnedCarAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "usable_capacity_kwh", "max_ac_kw", "max_dc_kw", "created_at")
    search_fields = ("name", "owner__username")


@admin.register(CycleReadingImport)
class CycleReadingImportAdmin(admin.ModelAdmin):
    list_display = ("car", "owner", "cycle_count", "column_name", "imported_at")
    search_fields = ("car__name", "owner__username")
