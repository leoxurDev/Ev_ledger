"""Grouped dashboard and car-detail database queries (separate from views)."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from garage.models import CycleReadingImport, OwnedCar

from .calculations import (
    calculate_estimated_cycles,
    calculate_weighted_avg_rate,
    compute_dc_streak,
    round_inr,
    round_kwh,
)
from .charts import build_ac_dc_split_chart, build_monthly_spend_chart
from .models import ChargingSession

IST = ZoneInfo("Asia/Kolkata")
ZERO = Decimal("0")
ZERO_KWH = Decimal("0.000")
ZERO_INR = Decimal("0.00")


def _last_six_ist_months(now_ist: datetime) -> list[tuple[int, int, str, str]]:
    """Return 6 (year, month, short_label, full_label) tuples ending at now_ist's month."""
    year = now_ist.year
    month = now_ist.month
    months = []
    for _ in range(6):
        dt = datetime(year, month, 1, tzinfo=IST)
        months.append((year, month, dt.strftime("%b"), dt.strftime("%b %Y")))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    months.reverse()
    return months


def _build_car_summaries(user, cars: list[OwnedCar]) -> list[dict]:
    """Compute dashboard/detail metrics for a list of cars using grouped queries."""
    if not cars:
        return []

    car_ids = [car.id for car in cars]
    now_ist = timezone.now().astimezone(IST)
    six_months = _last_six_ist_months(now_ist)
    first_year, first_month, _, _ = six_months[0]
    six_month_start = datetime(first_year, first_month, 1, 0, 0, 0, tzinfo=IST)

    # Query 1: Grouped totals per (car_id, charger_type)
    grouped_totals = (
        ChargingSession.objects.filter(owner=user, car_id__in=car_ids)
        .values("car_id", "charger_type")
        .annotate(
            session_count=Count("id"),
            total_kwh=Sum("kwh_added"),
            total_spend=Sum("cost_inr"),
        )
    )

    totals_by_car = defaultdict(
        lambda: {
            "AC": {"count": 0, "kwh": ZERO_KWH, "spend": ZERO_INR},
            "DC": {"count": 0, "kwh": ZERO_KWH, "spend": ZERO_INR},
        }
    )
    for row in grouped_totals:
        ctype = row["charger_type"]
        totals_by_car[row["car_id"]][ctype] = {
            "count": row["session_count"] or 0,
            "kwh": round_kwh(row["total_kwh"]) if row["total_kwh"] is not None else ZERO_KWH,
            "spend": round_inr(row["total_spend"]) if row["total_spend"] is not None else ZERO_INR,
        }

    # Query 2: Grouped 6-month spend per (car_id, IST month)
    monthly_rows = (
        ChargingSession.objects.filter(
            owner=user,
            car_id__in=car_ids,
            charged_at__gte=six_month_start,
        )
        .annotate(month=TruncMonth("charged_at", tzinfo=IST))
        .values("car_id", "month")
        .annotate(total_spend=Sum("cost_inr"))
    )

    monthly_spend_map = defaultdict(lambda: defaultdict(lambda: ZERO_INR))
    for row in monthly_rows:
        m = row["month"]
        if m is None:
            continue
        if isinstance(m, datetime):
            if timezone.is_naive(m):
                m_ist = timezone.make_aware(m, IST)
            else:
                m_ist = m.astimezone(IST)
            ym = (m_ist.year, m_ist.month)
        else:
            ym = (m.year, m.month)
        monthly_spend_map[row["car_id"]][ym] += (
            round_inr(row["total_spend"]) if row["total_spend"] is not None else ZERO_INR
        )

    # Query 3: Batched ordered sessions across selected cars (kept capped at 51 per car)
    sessions_qs = (
        ChargingSession.objects.filter(owner=user, car_id__in=car_ids)
        .select_related("tariff")
        .order_by("car_id", "-charged_at", "-id")
        .only(
            "id",
            "car_id",
            "charger_type",
            "charged_at",
            "input_mode",
            "start_percent",
            "end_percent",
            "kwh_added",
            "applied_rate_inr",
            "cost_inr",
            "tariff_id",
            "tariff_name_snapshot",
            "odometer_km",
            "notes",
        )
    )

    sessions_by_car = defaultdict(list)
    for session in sessions_qs:
        bucket = sessions_by_car[session.car_id]
        if len(bucket) < 51:
            bucket.append(session)

    # Query 4: Latest manufacturer cycle import per car in one batched query
    latest_import_by_car = {}
    for imp in CycleReadingImport.objects.filter(owner=user, car_id__in=car_ids).order_by(
        "car_id", "-imported_at", "-id"
    ):
        latest_import_by_car.setdefault(imp.car_id, imp)

    summaries = []
    for car in cars:
        car_totals = totals_by_car[car.id]
        ac = car_totals["AC"]
        dc = car_totals["DC"]

        session_count = ac["count"] + dc["count"]
        total_kwh = ac["kwh"] + dc["kwh"]
        total_spend = ac["spend"] + dc["spend"]
        weighted_avg_rate = calculate_weighted_avg_rate(total_spend, total_kwh)
        estimated_cycles = calculate_estimated_cycles(total_kwh, car.usable_capacity_kwh)

        car_sessions = sessions_by_car[car.id]
        latest_session = car_sessions[0] if car_sessions else None
        latest_end_percent = latest_session.end_percent if latest_session else None
        recent_sessions = car_sessions[:5]
        battery_bars = [
            {
                "id": s.id,
                "start_percent": s.start_percent,
                "end_percent": s.end_percent,
                "width_percent": max(Decimal("0.0"), s.end_percent - s.start_percent),
                "charger_type": s.charger_type,
                "charged_at": s.charged_at,
                "kwh_added": s.kwh_added,
            }
            for s in recent_sessions
        ]

        dc_streak = compute_dc_streak(
            (s.charger_type for s in car_sessions),
            lookback_limit=50,
        )

        monthly_points = []
        car_month_map = monthly_spend_map[car.id]
        for year, month, short_lbl, full_lbl in six_months:
            monthly_points.append(
                {
                    "year": year,
                    "month": month,
                    "label": short_lbl,
                    "full_label": full_lbl,
                    "spend": car_month_map.get((year, month), ZERO_INR),
                }
            )

        monthly_chart = build_monthly_spend_chart(monthly_points)
        count_chart = build_ac_dc_split_chart(
            ac_value=Decimal(ac["count"]),
            dc_value=Decimal(dc["count"]),
            unit="sessions",
        )
        energy_chart = build_ac_dc_split_chart(
            ac_value=ac["kwh"],
            dc_value=dc["kwh"],
            unit="kWh",
        )

        summaries.append(
            {
                "car": car,
                "session_count": session_count,
                "total_kwh": total_kwh,
                "total_spend": total_spend,
                "weighted_avg_rate": weighted_avg_rate,
                "estimated_cycles": estimated_cycles,
                "latest_session": latest_session,
                "latest_end_percent": latest_end_percent,
                "ac": ac,
                "dc": dc,
                "recent_sessions": recent_sessions,
                "battery_bars": battery_bars,
                "dc_streak": dc_streak,
                "monthly_points": monthly_points,
                "monthly_chart": monthly_chart,
                "count_chart": count_chart,
                "energy_chart": energy_chart,
                "latest_cycle_import": latest_import_by_car.get(car.id),
            }
        )

    return summaries


def get_dashboard_data(user) -> dict:
    """Return full dashboard context for all cars owned by `user`."""
    cars = list(
        OwnedCar.objects.filter(owner=user)
        .select_related("catalogue_car")
        .order_by("name", "id")
    )
    car_summaries = _build_car_summaries(user, cars)

    total_sessions = sum(item["session_count"] for item in car_summaries)
    total_kwh = sum((item["total_kwh"] for item in car_summaries), ZERO_KWH)
    total_spend = sum((item["total_spend"] for item in car_summaries), ZERO_INR)
    any_dc_reminder = any(item["dc_streak"].show_reminder for item in car_summaries)

    return {
        "car_summaries": car_summaries,
        "has_cars": bool(car_summaries),
        "total_cars": len(car_summaries),
        "total_sessions": total_sessions,
        "total_kwh": total_kwh,
        "total_spend": total_spend,
        "overall_avg_rate": calculate_weighted_avg_rate(total_spend, total_kwh),
        "any_dc_reminder": any_dc_reminder,
    }


def get_car_detail_summary(user, car: OwnedCar) -> dict:
    """Return single-car summary using the same grouped query pipeline."""
    summaries = _build_car_summaries(user, [car])
    return summaries[0]
