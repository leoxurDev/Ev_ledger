"""CSV export helpers for charging sessions."""

import csv
import io
from datetime import datetime
from zoneinfo import ZoneInfo

from django.http import HttpResponse
from django.utils import timezone

from .calculations import sanitize_csv_cell
from .models import ChargingSession

IST = ZoneInfo("Asia/Kolkata")

CSV_HEADERS = [
    "date_time_ist",
    "car",
    "charger_type",
    "input_mode",
    "start_percent",
    "end_percent",
    "kwh_added",
    "rate_per_kwh_inr",
    "cost_inr",
    "tariff",
    "odometer_km",
    "notes",
]


def format_ist_export_timestamp(dt: datetime) -> str:
    """Format an aware/naive datetime in Asia/Kolkata ISO-like readable string."""
    if timezone.is_naive(dt):
        aware = timezone.make_aware(dt, IST)
    else:
        aware = dt.astimezone(IST)
    return aware.strftime("%Y-%m-%d %H:%M:%S %Z")


def build_sessions_csv_response(sessions, *, filename: str) -> HttpResponse:
    """Render charging sessions as a properly quoted, spreadsheet-safe UTF-8 CSV download."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(CSV_HEADERS)

    for session in sessions:
        tariff_label = (
            session.tariff_name_snapshot
            or (session.tariff.name if session.tariff_id else "Manual rate")
        )
        writer.writerow(
            [
                format_ist_export_timestamp(session.charged_at),
                sanitize_csv_cell(session.car.name),
                session.charger_type,
                session.input_mode,
                f"{session.start_percent:.1f}",
                f"{session.end_percent:.1f}",
                f"{session.kwh_added:.3f}",
                f"{session.applied_rate_inr:.2f}",
                f"{session.cost_inr:.2f}",
                sanitize_csv_cell(tariff_label),
                "" if session.odometer_km is None else str(session.odometer_km),
                sanitize_csv_cell(session.notes),
            ]
        )

    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
