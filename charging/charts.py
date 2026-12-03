"""Chart geometry builders for lightweight inline SVG charts."""

from decimal import Decimal
from typing import Sequence

from .calculations import format_inr

ZERO = Decimal("0")


def build_monthly_spend_chart(monthly_points: Sequence[dict]) -> dict:
    """
    Build SVG bar geometry for 6 consecutive IST months.

    `monthly_points` items: {"label": "Jul", "full_label": "Jul 2026", "spend": Decimal}
    """
    width = 360
    height = 152
    left_pad = 12
    right_pad = 12
    top_pad = 22
    bottom_pad = 30
    plot_width = width - left_pad - right_pad
    plot_height = height - top_pad - bottom_pad

    count = max(len(monthly_points), 1)
    slot_width = plot_width / count
    bar_width = min(32.0, slot_width * 0.56)

    max_spend = max((pt["spend"] for pt in monthly_points), default=ZERO)
    bars = []
    for idx, pt in enumerate(monthly_points):
        spend = pt["spend"] or ZERO
        if max_spend > ZERO and spend > ZERO:
            ratio = float(spend / max_spend)
            bar_h = max(4.0, ratio * plot_height)
        else:
            bar_h = 2.0

        cx = left_pad + slot_width * (idx + 0.5)
        x = round(cx - bar_width / 2, 1)
        y = round(top_pad + plot_height - bar_h, 1)
        bars.append(
            {
                "x": x,
                "y": y,
                "cx": round(cx, 1),
                "width": round(bar_width, 1),
                "height": round(bar_h, 1),
                "label": pt["label"],
                "full_label": pt["full_label"],
                "spend": spend,
                "spend_formatted": format_inr(spend),
                "is_zero": spend <= ZERO,
                "value_y": round(max(12.0, y - 5.0), 1),
            }
        )

    baseline_y = top_pad + plot_height
    return {
        "width": width,
        "height": height,
        "baseline_y": baseline_y,
        "bars": bars,
        "has_data": max_spend > ZERO,
        "max_formatted": format_inr(max_spend),
    }


def build_ac_dc_split_chart(*, ac_value: Decimal, dc_value: Decimal, unit: str) -> dict:
    """Build horizontal SVG comparison bars for AC vs DC counts or energy."""
    ac = ac_value or ZERO
    dc = dc_value or ZERO
    total = ac + dc
    max_val = max(ac, dc)

    track_x = 46
    track_w = 210
    ac_w = round(float(ac / max_val) * track_w, 1) if max_val > ZERO and ac > ZERO else 0.0
    dc_w = round(float(dc / max_val) * track_w, 1) if max_val > ZERO and dc > ZERO else 0.0

    if ac > ZERO and ac_w < 6.0:
        ac_w = 6.0
    if dc > ZERO and dc_w < 6.0:
        dc_w = 6.0

    ac_pct = int(round(float(ac / total * 100))) if total > ZERO else 0
    dc_pct = 100 - ac_pct if total > ZERO else 0

    return {
        "width": 340,
        "height": 76,
        "track_x": track_x,
        "track_w": track_w,
        "ac_w": ac_w,
        "dc_w": dc_w,
        "ac_value": ac,
        "dc_value": dc,
        "ac_pct": ac_pct,
        "dc_pct": dc_pct,
        "unit": unit,
        "has_data": total > ZERO,
    }
