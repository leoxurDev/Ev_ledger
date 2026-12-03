"""Account initialization and helper services."""

from decimal import Decimal

from django.db import transaction

from .models import UserSettings

EXAMPLE_TARIFFS = (
    ("Home", Decimal("8.00"), True),
    ("Public AC", Decimal("18.00"), False),
    ("Public DC", Decimal("24.00"), False),
)


def get_user_settings(user) -> UserSettings:
    """Return existing UserSettings or create defaults for the given user."""
    settings_obj, _ = UserSettings.objects.get_or_create(user=user)
    return settings_obj


@transaction.atomic
def initialize_new_user(user) -> None:
    """Create initial settings and three editable example tariffs for a new user."""
    from charging.models import Tariff

    UserSettings.objects.get_or_create(user=user)
    if not Tariff.objects.filter(owner=user).exists():
        for name, rate, is_default in EXAMPLE_TARIFFS:
            Tariff.objects.create(
                owner=user,
                name=name,
                rate_per_kwh_inr=rate,
                is_default=is_default,
                is_example=True,
            )
