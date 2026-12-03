"""Standalone unit tests for pure Python charging calculations (no Django required)."""

import unittest
from decimal import Decimal

from charging.calculations import (
    CalculationError,
    calculate_estimated_cycles,
    calculate_kwh_mode,
    calculate_percent_mode,
    calculate_weighted_avg_rate,
    compute_dc_streak,
    crossed_three_dc_threshold,
    format_inr,
    sanitize_csv_cell,
)


class ChargingCalculationsTests(unittest.TestCase):
    def test_percent_mode_exact_example(self):
        result = calculate_percent_mode(
            start_percent=Decimal("20"),
            end_percent=Decimal("80"),
            capacity_kwh=Decimal("40"),
            rate_inr=Decimal("18.50"),
        )
        self.assertEqual(result.start_percent, Decimal("20.0"))
        self.assertEqual(result.end_percent, Decimal("80.0"))
        self.assertEqual(result.kwh_added, Decimal("24.000"))
        self.assertEqual(result.applied_rate_inr, Decimal("18.50"))
        self.assertEqual(result.cost_inr, Decimal("444.00"))

    def test_percent_mode_rejects_invalid_ranges(self):
        with self.assertRaises(CalculationError):
            calculate_percent_mode(
                start_percent=Decimal("80"),
                end_percent=Decimal("80"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("10"),
            )
        with self.assertRaises(CalculationError):
            calculate_percent_mode(
                start_percent=Decimal("-1"),
                end_percent=Decimal("50"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("10"),
            )
        with self.assertRaises(CalculationError):
            calculate_percent_mode(
                start_percent=Decimal("10"),
                end_percent=Decimal("101"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("10"),
            )

    def test_kwh_mode_with_explicit_start(self):
        result = calculate_kwh_mode(
            kwh_added=Decimal("12"),
            capacity_kwh=Decimal("40"),
            rate_inr=Decimal("18.50"),
            start_percent=Decimal("10"),
        )
        self.assertEqual(result.start_percent, Decimal("10.0"))
        self.assertEqual(result.end_percent, Decimal("40.0"))
        self.assertEqual(result.kwh_added, Decimal("12.000"))
        self.assertEqual(result.cost_inr, Decimal("222.00"))

    def test_kwh_mode_uses_prior_end_and_rejects_overfill_or_near_full(self):
        result = calculate_kwh_mode(
            kwh_added=Decimal("10"),
            capacity_kwh=Decimal("40"),
            rate_inr=Decimal("8.00"),
            start_percent=None,
            prior_end_percent=Decimal("50.0"),
        )
        self.assertEqual(result.start_percent, Decimal("50.0"))
        self.assertEqual(result.end_percent, Decimal("75.0"))

        with self.assertRaises(CalculationError) as ctx_missing:
            calculate_kwh_mode(
                kwh_added=Decimal("10"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("8.00"),
                start_percent=None,
                prior_end_percent=None,
            )
        self.assertEqual(ctx_missing.exception.code, "missing_prior")

        with self.assertRaises(CalculationError) as ctx_near_full:
            calculate_kwh_mode(
                kwh_added=Decimal("0.04"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("8.00"),
                start_percent=None,
                prior_end_percent=Decimal("99.9"),
            )
        self.assertEqual(ctx_near_full.exception.code, "prior_near_full")

        with self.assertRaises(CalculationError) as ctx_overfill:
            calculate_kwh_mode(
                kwh_added=Decimal("15"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("8.00"),
                start_percent=None,
                prior_end_percent=Decimal("80.0"),
            )
        self.assertEqual(ctx_overfill.exception.code, "would_overfill")

    def test_kwh_mode_never_clips_explicit_overfill(self):
        with self.assertRaises(CalculationError) as ctx:
            calculate_kwh_mode(
                kwh_added=Decimal("10"),
                capacity_kwh=Decimal("40"),
                rate_inr=Decimal("8.00"),
                start_percent=Decimal("90.0"),
            )
        self.assertEqual(ctx.exception.code, "would_overfill")

    def test_cycles_and_weighted_avg(self):
        self.assertEqual(
            calculate_estimated_cycles(Decimal("80.000"), Decimal("40.00")),
            Decimal("2.00"),
        )
        self.assertEqual(
            calculate_weighted_avg_rate(Decimal("666.00"), Decimal("36.000")),
            Decimal("18.50"),
        )
        self.assertIsNone(calculate_weighted_avg_rate(Decimal("0"), Decimal("0")))

    def test_indian_rupee_formatting(self):
        self.assertEqual(format_inr(Decimal("0")), "₹0.00")
        self.assertEqual(format_inr(Decimal("444.00")), "₹444.00")
        self.assertEqual(format_inr(Decimal("1234.50")), "₹1,234.50")
        self.assertEqual(format_inr(Decimal("123456.50")), "₹1,23,456.50")
        self.assertEqual(format_inr(Decimal("12345678.90")), "₹1,23,45,678.90")

    def test_dc_streak_and_threshold(self):
        self.assertFalse(compute_dc_streak(["DC", "DC", "AC"]).show_reminder)
        s3 = compute_dc_streak(["DC", "DC", "DC", "AC"])
        self.assertTrue(s3.show_reminder)
        self.assertEqual(s3.badge_text, "DC streak: 3/3")
        self.assertEqual(s3.reminder_text, "Use AC for your next charge")

        s4 = compute_dc_streak(["DC", "DC", "DC", "DC", "AC"])
        self.assertTrue(s4.show_reminder)
        self.assertEqual(s4.badge_text, "4 in a row")

        s_reset = compute_dc_streak(["AC", "DC", "DC", "DC"])
        self.assertFalse(s_reset.show_reminder)
        self.assertEqual(s_reset.count, 0)

        s_capped = compute_dc_streak(["DC"] * 51)
        self.assertTrue(s_capped.is_capped)
        self.assertEqual(s_capped.badge_text, "50+ in a row")

        self.assertTrue(crossed_three_dc_threshold(2, 3))
        self.assertFalse(crossed_three_dc_threshold(3, 4))

    def test_csv_formula_sanitization(self):
        self.assertEqual(sanitize_csv_cell("=SUM(A1:A2)"), "'=SUM(A1:A2)")
        self.assertEqual(sanitize_csv_cell("+cmd"), "'+cmd")
        self.assertEqual(sanitize_csv_cell("Fast DC at highway"), "Fast DC at highway")


if __name__ == "__main__":
    unittest.main()
