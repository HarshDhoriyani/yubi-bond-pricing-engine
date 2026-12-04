import unittest
from datetime import date
from decimal import Decimal, localcontext

from yubi_bond.conventions import coupon_schedule, year_fraction
from yubi_bond.engine import price_bond, solve_yield
from yubi_bond.models import Bond, DayCount


class ConventionTests(unittest.TestCase):
    def test_schedule_is_maturity_anchored_and_clamps_month_end(self) -> None:
        schedule = coupon_schedule(date(2024, 1, 31), date(2025, 1, 31), 12)
        self.assertEqual(schedule[1], date(2024, 2, 29))
        self.assertEqual(schedule[2], date(2024, 3, 31))
        self.assertEqual(schedule[-1], date(2025, 1, 31))

    def test_actual_actual_isda_splits_leap_year(self) -> None:
        value = year_fraction(date(2019, 12, 31), date(2020, 1, 2), DayCount.ACT_ACT_ISDA)
        with localcontext() as context:
            context.prec = 34
            expected = Decimal(1) / 365 + Decimal(1) / 366
        self.assertEqual(value, expected)

    def test_day_count_conventions(self) -> None:
        start, end = date(2024, 1, 30), date(2024, 2, 29)
        with localcontext() as context:
            context.prec = 34
            expected_30 = Decimal(30) / 360
            expected_29 = Decimal(29) / 360
            expected_365 = Decimal(30) / 365
        self.assertEqual(year_fraction(start, end, DayCount.ACT_360), expected_30)
        self.assertEqual(year_fraction(start, end, DayCount.ACT_365F), expected_365)
        self.assertEqual(year_fraction(start, end, DayCount.THIRTY_E_360), expected_29)

    def test_us_30_360_february_end_rules(self) -> None:
        start, end = date(2024, 2, 29), date(2024, 3, 31)
        with localcontext() as context:
            context.prec = 34
            us_fraction = year_fraction(start, end, DayCount.THIRTY_US_360)
            euro_fraction = year_fraction(start, end, DayCount.THIRTY_E_360)
            self.assertEqual(us_fraction, Decimal(30) / 360)
            self.assertEqual(euro_fraction, Decimal(31) / 360)

    def test_act_act_icma_requires_reference_period_and_frequency(self) -> None:
        start, end = date(2024, 1, 31), date(2024, 7, 31)
        fraction = year_fraction(
            start,
            end,
            DayCount.ACT_ACT_ICMA,
            reference_period_start=start,
            reference_period_end=end,
            frequency=2,
        )
        self.assertEqual(fraction, Decimal("0.5"))
        with self.assertRaises(ValueError):
            year_fraction(start, end, DayCount.ACT_ACT_ICMA)

    def test_day_count_precision_ignores_callers_context(self) -> None:
        start, end = date(2019, 12, 31), date(2020, 1, 2)
        expected = year_fraction(start, end, DayCount.ACT_ACT_ISDA)
        with localcontext() as context:
            context.prec = 6
            actual = year_fraction(start, end, DayCount.ACT_ACT_ISDA)
        self.assertEqual(actual, expected)


class PricingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bond = Bond(
            identifier="TEST",
            issue_date=date(2024, 1, 31),
            maturity_date=date(2028, 1, 31),
            face_value=Decimal("100"),
            annual_coupon_rate=Decimal("0.05"),
            frequency=2,
            day_count=DayCount.ACT_ACT_ISDA,
        )

    def price(self, settlement: date, rate: Decimal):
        return price_bond(
            self.bond, settlement, rate, Decimal(100), Decimal(1000), Decimal("-1.5")
        )

    def test_clean_dirty_identity_and_zero_accrual_on_coupon_date(self) -> None:
        result = self.price(date(2025, 1, 31), Decimal("0.04"))
        self.assertEqual(result.accrued_interest, Decimal(0))
        self.assertEqual(result.clean_price, result.dirty_price)
        between_coupons = self.price(date(2025, 2, 15), Decimal("0.04"))
        self.assertGreater(between_coupons.accrued_interest, 0)
        with localcontext() as context:
            context.prec = 34
            self.assertEqual(
                between_coupons.clean_price + between_coupons.accrued_interest,
                between_coupons.dirty_price,
            )

    def test_price_yield_round_trip(self) -> None:
        settlement = date(2025, 2, 15)
        original_yield = Decimal("0.04321")
        quoted_price = self.price(settlement, original_yield).clean_price
        recovered = solve_yield(self.bond, settlement, quoted_price)
        self.assertLess(abs(recovered - original_yield), Decimal("1e-10"))

    def test_known_zero_coupon_price(self) -> None:
        bond = Bond(
            identifier="ZERO",
            issue_date=date(2025, 1, 1),
            maturity_date=date(2026, 1, 1),
            face_value=Decimal("100"),
            annual_coupon_rate=Decimal(0),
            frequency=1,
            day_count=DayCount.ACT_365F,
        )
        result = price_bond(
            bond, date(2025, 1, 1), Decimal("0.1"),
            Decimal(100), Decimal(1000), Decimal("-1")
        )
        with localcontext() as context:
            context.prec = 34
            expected = Decimal(100) / Decimal("1.1")
        self.assertEqual(result.dirty_price, expected)

    def test_coupon_bond_prices_at_par_when_coupon_matches_yield(self) -> None:
        bond = Bond(
            identifier="PAR",
            issue_date=date(2024, 1, 30),
            maturity_date=date(2027, 1, 30),
            face_value=Decimal("100"),
            annual_coupon_rate=Decimal("0.05"),
            frequency=1,
            day_count=DayCount.THIRTY_E_360,
        )
        result = price_bond(
            bond, date(2024, 1, 30), Decimal("0.05"),
            Decimal(100), Decimal(1000), Decimal("-1")
        )
        with localcontext() as context:
            context.prec = 34
            self.assertLess(abs(result.dirty_price - Decimal(100)), Decimal("1e-30"))

    def test_act_act_icma_short_first_coupon_stub(self) -> None:
        bond = Bond(
            identifier="ICMA-STUB",
            issue_date=date(2024, 2, 29),
            maturity_date=date(2025, 1, 31),
            face_value=Decimal("100"),
            annual_coupon_rate=Decimal("0.06"),
            frequency=2,
            day_count=DayCount.ACT_ACT_ICMA,
        )
        result = price_bond(
            bond, date(2024, 2, 29), Decimal("0.04"),
            Decimal(100), Decimal(1000), Decimal("-1")
        )
        with localcontext() as context:
            context.prec = 34
            first_stub_fraction = Decimal(153) / Decimal(182) / Decimal(2)
            first_payment_time = first_stub_fraction
            maturity_time = first_stub_fraction + Decimal("0.5")
            first_coupon = Decimal(100) * Decimal("0.06") * first_stub_fraction
            expected = (
                first_coupon / (Decimal("1.02") ** (Decimal(2) * first_payment_time))
                + Decimal("103")
                / (Decimal("1.02") ** (Decimal(2) * maturity_time))
            )
            self.assertLess(abs(result.dirty_price - expected), Decimal("1e-30"))

        settled = price_bond(
            bond, date(2024, 5, 31), Decimal("0.04"),
            Decimal(100), Decimal(1000), Decimal("-1")
        )
        with localcontext() as context:
            context.prec = 34
            first_coupon = Decimal(100) * Decimal("0.06") * Decimal(153) / Decimal(364)
            accrued = Decimal(100) * Decimal("0.06") * Decimal(92) / Decimal(364)
            first_payment_time = Decimal(61) / Decimal(364)
            maturity_time = first_payment_time + Decimal("0.5")
            expected_dirty = (
                first_coupon / (Decimal("1.02") ** (Decimal(2) * first_payment_time))
                + Decimal("103") / (Decimal("1.02") ** (Decimal(2) * maturity_time))
            )
            self.assertLess(abs(settled.dirty_price - expected_dirty), Decimal("1e-30"))
            self.assertLess(abs(settled.accrued_interest - accrued), Decimal("1e-30"))
        recovered_yield = solve_yield(bond, date(2024, 5, 31), settled.clean_price)
        self.assertLess(abs(recovered_yield - Decimal("0.04")), Decimal("1e-10"))

    def test_pricing_uses_fixed_precision_independent_of_caller_context(self) -> None:
        settlement = date(2025, 2, 15)
        yield_rate = Decimal("0.04321")
        expected = self.price(settlement, yield_rate)
        expected_yield = solve_yield(self.bond, settlement, expected.clean_price)
        with localcontext() as context:
            context.prec = 6
            actual = self.price(settlement, yield_rate)
            actual_yield = solve_yield(self.bond, settlement, expected.clean_price)
        self.assertEqual(actual.dirty_price, expected.dirty_price)
        self.assertEqual(actual.clean_price, expected.clean_price)
        self.assertEqual(actual.demand_quantity, expected.demand_quantity)
        self.assertEqual(actual_yield, expected_yield)

    def test_dv01_matches_central_finite_difference(self) -> None:
        settlement = date(2025, 2, 15)
        yield_rate = Decimal("0.04321")
        bump = Decimal("0.0001")
        center = self.price(settlement, yield_rate)
        down = self.price(settlement, yield_rate - bump).dirty_price
        up = self.price(settlement, yield_rate + bump).dirty_price
        finite_difference = (down - up) / 2
        relative_error = abs(finite_difference - center.dv01) / center.dv01
        self.assertLess(relative_error, Decimal("0.000001"))

    def test_price_monotonicity_and_positive_risk_metrics(self) -> None:
        low_yield = self.price(date(2025, 2, 15), Decimal("0.03"))
        high_yield = self.price(date(2025, 2, 15), Decimal("0.06"))
        self.assertGreater(low_yield.clean_price, high_yield.clean_price)
        self.assertGreater(low_yield.dv01, 0)
        self.assertGreater(low_yield.modified_duration, 0)

    def test_constant_elasticity_demand(self) -> None:
        settlement = date(2025, 2, 15)
        reference = self.price(settlement, Decimal("0.05")).clean_price
        base = price_bond(
            self.bond, settlement, Decimal("0.05"),
            reference, Decimal("200"), Decimal("-1.7")
        )
        bumped = price_bond(
            self.bond, settlement, Decimal("0.06"),
            reference, Decimal("200"), Decimal("-1.7")
        )
        self.assertEqual(base.demand_quantity, Decimal(200))
        self.assertGreater(bumped.demand_quantity, base.demand_quantity)

    def test_rejects_invalid_settlement_yield_and_demand(self) -> None:
        with self.assertRaises(ValueError):
            self.price(date(2023, 12, 31), Decimal("0.04"))
        with self.assertRaises(ValueError):
            self.price(date(2025, 2, 15), Decimal("-2"))
        with self.assertRaises(ValueError):
            price_bond(
                self.bond, date(2025, 2, 15), Decimal("0.04"),
                Decimal(100), Decimal(100), Decimal("0.2")
            )

    def test_yield_solver_rejects_unattainable_price(self) -> None:
        with self.assertRaises(ValueError):
            solve_yield(self.bond, date(2025, 2, 15), Decimal("1e100"))
        with self.assertRaises(ValueError):
            solve_yield(self.bond, date(2025, 2, 15), Decimal("NaN"))


if __name__ == "__main__":
    unittest.main()
