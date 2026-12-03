"""Template filters for Indian rupee formatting and IST timestamps."""

from zoneinfo import ZoneInfo

from django import template
from django.utils import timezone

from charging.calculations import format_inr

register = template.Library()
IST = ZoneInfo("Asia/Kolkata")


@register.filter(name="inr")
def inr_filter(value):
    """Format a numeric value with Indian digit grouping and ₹ prefix."""
    if value is None or value == "":
        return "—"
    return format_inr(value)


@register.filter(name="ist_datetime")
def ist_datetime_filter(value, fmt: str = "%d %b %Y, %I:%M %p IST"):
    """Format a datetime in Asia/Kolkata (IST)."""
    if not value:
        return ""
    if timezone.is_naive(value):
        aware = timezone.make_aware(value, IST)
    else:
        aware = value.astimezone(IST)
    return aware.strftime(fmt)
