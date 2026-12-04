import unittest
from datetime import date
from decimal import Decimal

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
        self.assertEqual(value, Decimal(1) / 365 + Decimal(1) / 366)

    def test_day_count_conventions(self) -> None:
        start, end = date(2024, 1, 30), date(2024, 2, 29)
        self.assertEqual(year_fraction(start, end, DayCount.ACT_360), Decimal(30) / 360)
        self.assertEqual(year_fraction(start, end, DayCount.ACT_365F), Decimal(30) / 365)
        self.assertEqual(year_fraction(start, end, DayCount.THIRTY_E_360), Decimal(29) / 360)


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


if __name__ == "__main__":
    unittest.main()
