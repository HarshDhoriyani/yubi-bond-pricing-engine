from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class DayCount(StrEnum):
    ACT_ACT_ISDA = "ACT/ACT_ISDA"
    ACT_360 = "ACT/360"
    ACT_365F = "ACT/365F"
    ACT_ACT_ICMA = "ACT/ACT_ICMA"
    THIRTY_E_360 = "30E/360"
    THIRTY_US_360 = "30/360_US"


@dataclass(frozen=True, slots=True)
class Bond:
    identifier: str
    issue_date: date
    maturity_date: date
    face_value: Decimal
    annual_coupon_rate: Decimal
    frequency: int
    day_count: DayCount

    def __post_init__(self) -> None:
        if not self.identifier.strip():
            raise ValueError("identifier must not be empty")
        if self.issue_date >= self.maturity_date:
            raise ValueError("issue_date must precede maturity_date")
        if not self.face_value.is_finite() or not self.annual_coupon_rate.is_finite():
            raise ValueError("face_value and annual_coupon_rate must be finite")
        if self.face_value <= 0:
            raise ValueError("face_value must be positive")
        if self.annual_coupon_rate < 0:
            raise ValueError("annual_coupon_rate must not be negative")
        if self.frequency not in {1, 2, 3, 4, 6, 12}:
            raise ValueError("frequency must be a positive divisor of 12")


@dataclass(frozen=True, slots=True)
class PricingResult:
    identifier: str
    settlement_date: date
    yield_rate: Decimal
    accrued_interest: Decimal
    clean_price: Decimal
    dirty_price: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    dv01: Decimal
    demand_quantity: Decimal
