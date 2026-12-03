"""Pure Python charging arithmetic, Indian rupee formatting, DC streak, and CSV safety helpers.

This module intentionally has zero Django dependencies so it can be unit-tested standalone.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Iterable, Optional

PCT_QUANT = Decimal("0.1")
KWH_QUANT = Decimal("0.001")
INR_QUANT = Decimal("0.01")
CYCLE_QUANT = Decimal("0.01")
HUNDRED = Decimal("100")
ZERO = Decimal("0")


class CalculationError(ValueError):
    """Domain validation error carrying an optional field name and machine code."""

    def __init__(self, message: str, *, field: str = "__all__", code: str = "invalid"):
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code


@dataclass(frozen=True)
class SessionCalculationResult:
    start_percent: Decimal
    end_percent: Decimal
    kwh_added: Decimal
    applied_rate_inr: Decimal
    cost_inr: Decimal


@dataclass(frozen=True)
class DCStreakInfo:
    count: int
    is_capped: bool
    show_reminder: bool
    badge_text: str
    reminder_text: str


def _to_decimal(value, *, field: str) -> Decimal:
    if isinstance(value, Decimal):
        d = value
    elif value is None or str(value).strip() == "":
        raise CalculationError("This value is required.", field=field, code="required")
    else:
        try:
            d = Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise CalculationError("Enter a valid number.", field=field, code="invalid_number") from exc

    if not d.is_finite():
        raise CalculationError("Number must be finite.", field=field, code="not_finite")
    return d


def round_pct(value) -> Decimal:
    return _to_decimal(value, field="percent").quantize(PCT_QUANT, rounding=ROUND_HALF_UP)


def round_kwh(value) -> Decimal:
    return _to_decimal(value, field="kwh_added").quantize(KWH_QUANT, rounding=ROUND_HALF_UP)


def round_inr(value) -> Decimal:
    return _to_decimal(value, field="rate").quantize(INR_QUANT, rounding=ROUND_HALF_UP)


def round_cycles(value) -> Decimal:
    return _to_decimal(value, field="cycles").quantize(CYCLE_QUANT, rounding=ROUND_HALF_UP)


def validate_positive_rate(rate_inr) -> Decimal:
    rate = round_inr(rate_inr)
    if rate <= ZERO:
        raise CalculationError(
            "Tariff rate must be greater than ₹0.00/kWh.",
            field="manual_rate_inr",
            code="nonpositive_rate",
        )
    return rate


def calculate_percent_mode(
    *,
    start_percent,
    end_percent,
    capacity_kwh,
    rate_inr,
) -> SessionCalculationResult:
    """Calculate energy added and cost from start % and end %."""
    cap = _to_decimal(capacity_kwh, field="car")
    if cap <= ZERO:
        raise CalculationError("Car usable capacity must be positive.", field="car", code="invalid_capacity")

    rate_q = validate_positive_rate(rate_inr)
    start_d = _to_decimal(start_percent, field="start_percent")
    end_d = _to_decimal(end_percent, field="end_percent")
    start_q = start_d.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)
    end_q = end_d.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)

    if start_q < Decimal("0.0") or start_q >= Decimal("100.0"):
        raise CalculationError(
            "Start % must be between 0.0 and 99.9.",
            field="start_percent",
            code="invalid_start_percent",
        )
    if end_q <= Decimal("0.0") or end_q > Decimal("100.0"):
        raise CalculationError(
            "End % must be greater than 0.0 and at most 100.0.",
            field="end_percent",
            code="invalid_end_percent",
        )
    if end_q <= start_q:
        raise CalculationError(
            "End % must be strictly greater than start %.",
            field="end_percent",
            code="end_not_after_start",
        )

    kwh_q = ((end_q - start_q) * cap / HUNDRED).quantize(KWH_QUANT, rounding=ROUND_HALF_UP)
    if kwh_q <= ZERO:
        raise CalculationError(
            "Energy added must be greater than 0.000 kWh.",
            field="end_percent",
            code="zero_energy",
        )

    cost_q = (kwh_q * rate_q).quantize(INR_QUANT, rounding=ROUND_HALF_UP)
    return SessionCalculationResult(
        start_percent=start_q,
        end_percent=end_q,
        kwh_added=kwh_q,
        applied_rate_inr=rate_q,
        cost_inr=cost_q,
    )


def calculate_kwh_mode(
    *,
    kwh_added,
    capacity_kwh,
    rate_inr,
    start_percent=None,
    prior_end_percent=None,
) -> SessionCalculationResult:
    """Calculate end % and cost from kWh added and optional/inferred start %."""
    cap = _to_decimal(capacity_kwh, field="car")
    if cap <= ZERO:
        raise CalculationError("Car usable capacity must be positive.", field="car", code="invalid_capacity")

    rate_q = validate_positive_rate(rate_inr)
    kwh_d = _to_decimal(kwh_added, field="kwh_added")
    kwh_q = kwh_d.quantize(KWH_QUANT, rounding=ROUND_HALF_UP)

    if kwh_q <= ZERO:
        raise CalculationError(
            "Energy added must be greater than 0 kWh.",
            field="kwh_added",
            code="nonpositive_kwh",
        )
    if kwh_q > cap:
        raise CalculationError(
            f"Energy added ({kwh_q} kWh) cannot exceed usable battery capacity ({cap} kWh).",
            field="kwh_added",
            code="exceeds_capacity",
        )

    if start_percent is not None and str(start_percent).strip() != "":
        start_q = _to_decimal(start_percent, field="start_percent").quantize(
            PCT_QUANT, rounding=ROUND_HALF_UP
        )
        if start_q < Decimal("0.0") or start_q >= Decimal("100.0"):
            raise CalculationError(
                "Start % must be between 0.0 and 99.9.",
                field="start_percent",
                code="invalid_start_percent",
            )
        raw_end = start_q + (HUNDRED * kwh_q / cap)
        if raw_end > Decimal("100.0"):
            raise CalculationError(
                f"Adding {kwh_q} kWh from {start_q}% would exceed 100.0% battery capacity. "
                "Verify the starting % or kWh added.",
                field="kwh_added",
                code="would_overfill",
            )
    else:
        if prior_end_percent is None:
            raise CalculationError(
                "No earlier session exists for this car. Enter the actual starting %.",
                field="start_percent",
                code="missing_prior",
            )
        prior_q = _to_decimal(prior_end_percent, field="start_percent").quantize(
            PCT_QUANT, rounding=ROUND_HALF_UP
        )
        if prior_q >= Decimal("99.9"):
            raise CalculationError(
                f"The latest earlier session ended at {prior_q}%. Enter the actual starting %.",
                field="start_percent",
                code="prior_near_full",
            )
        raw_end = prior_q + (HUNDRED * kwh_q / cap)
        if raw_end > Decimal("100.0"):
            raise CalculationError(
                f"Using the previous session's {prior_q}% end would exceed 100.0%. "
                "Enter the actual starting %.",
                field="start_percent",
                code="would_overfill",
            )
        start_q = prior_q

    end_q = raw_end.quantize(PCT_QUANT, rounding=ROUND_HALF_UP)
    cost_q = (kwh_q * rate_q).quantize(INR_QUANT, rounding=ROUND_HALF_UP)
    return SessionCalculationResult(
        start_percent=start_q,
        end_percent=end_q,
        kwh_added=kwh_q,
        applied_rate_inr=rate_q,
        cost_inr=cost_q,
    )


def calculate_weighted_avg_rate(total_spend_inr: Decimal, total_kwh: Decimal) -> Optional[Decimal]:
    """Compute weighted average ₹/kWh = total spend / total kWh."""
    if total_kwh is None or total_kwh <= ZERO:
        return None
    spend = total_spend_inr or ZERO
    return (spend / total_kwh).quantize(INR_QUANT, rounding=ROUND_HALF_UP)


def calculate_estimated_cycles(total_kwh: Decimal, usable_capacity_kwh: Decimal) -> Decimal:
    """Compute estimated equivalent full cycles = total logged kWh / usable capacity."""
    if usable_capacity_kwh is None or usable_capacity_kwh <= ZERO:
        return Decimal("0.00")
    kwh = total_kwh or ZERO
    return (kwh / usable_capacity_kwh).quantize(CYCLE_QUANT, rounding=ROUND_HALF_UP)


def format_inr(amount) -> str:
    """Format a rupee value using Indian digit grouping, e.g. ₹1,23,456.50."""
    if amount is None:
        return "₹0.00"
    value = _to_decimal(amount, field="amount").quantize(INR_QUANT, rounding=ROUND_HALF_UP)
    sign = "-" if value < ZERO else ""
    abs_str = f"{abs(value):.2f}"
    integer_part, decimal_part = abs_str.split(".")

    if len(integer_part) <= 3:
        grouped = integer_part
    else:
        last_three = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ",".join(reversed(groups)) + "," + last_three

    return f"{sign}₹{grouped}.{decimal_part}"


def compute_dc_streak(
    ordered_charger_types: Iterable[str],
    *,
    lookback_limit: int = 50,
) -> DCStreakInfo:
    """
    Compute consecutive DC sessions from newest-first charger types.

    Expects `ordered_charger_types` ordered by (-charged_at, -id).
    """
    consecutive = 0
    for index, charger_type in enumerate(ordered_charger_types):
        if charger_type != "DC":
            break
        consecutive += 1
        if index >= lookback_limit:
            break

    is_capped = consecutive > lookback_limit
    display_count = lookback_limit if is_capped else consecutive

    if consecutive < 3:
        return DCStreakInfo(
            count=display_count,
            is_capped=False,
            show_reminder=False,
            badge_text=f"DC streak: {display_count}/3",
            reminder_text="",
        )

    if consecutive == 3:
        return DCStreakInfo(
            count=3,
            is_capped=False,
            show_reminder=True,
            badge_text="DC streak: 3/3",
            reminder_text="Use AC for your next charge",
        )

    count_label = f"{lookback_limit}+" if is_capped else str(display_count)
    return DCStreakInfo(
        count=display_count,
        is_capped=is_capped,
        show_reminder=True,
        badge_text=f"{count_label} in a row",
        reminder_text="Use AC for your next charge",
    )


def crossed_three_dc_threshold(before_count: int, after_count: int) -> bool:
    """Return True only when a save pushes the streak from <3 to >=3."""
    return before_count < 3 and after_count >= 3


def sanitize_csv_cell(value: Optional[str]) -> str:
    """Neutralize spreadsheet formula prefixes in exported user text."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    if text[0] in ("=", "+", "-", "@", "\t", "\r") or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text
