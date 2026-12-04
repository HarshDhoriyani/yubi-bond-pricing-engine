from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from .conventions import coupon_schedule, year_fraction
from .models import Bond, PricingResult

_ONE = Decimal(1)
_ZERO = Decimal(0)
_BASIS_POINT = Decimal("0.0001")


@dataclass(frozen=True, slots=True)
class _CashFlow:
    payment_date: date
    amount: Decimal


def _validate_settlement(bond: Bond, settlement_date: date) -> None:
    if not bond.issue_date <= settlement_date < bond.maturity_date:
        raise ValueError("settlement_date must be on/after issue and before maturity")


def _accrued_interest(bond: Bond, settlement_date: date, schedule: list[date]) -> Decimal:
    for start, end in zip(schedule, schedule[1:]):
        if start <= settlement_date < end:
            return (
                bond.face_value
                * bond.annual_coupon_rate
                * year_fraction(start, settlement_date, bond.day_count)
            )
    raise ValueError("settlement_date is outside the coupon schedule")


def _cash_flows(bond: Bond, settlement_date: date, schedule: list[date]) -> list[_CashFlow]:
    flows: list[_CashFlow] = []
    for start, payment_date in zip(schedule, schedule[1:]):
        if payment_date <= settlement_date:
            continue
        coupon = (
            bond.face_value
            * bond.annual_coupon_rate
            * year_fraction(start, payment_date, bond.day_count)
        )
        amount = coupon + (bond.face_value if payment_date == bond.maturity_date else _ZERO)
        flows.append(_CashFlow(payment_date, amount))
    if not flows:
        raise ValueError("bond has no cash flows after settlement")
    return flows


def _dirty_price(
    bond: Bond,
    settlement_date: date,
    yield_rate: Decimal,
    flows: list[_CashFlow],
) -> Decimal:
    if yield_rate <= -Decimal(bond.frequency):
        raise ValueError("yield_rate must be greater than negative coupon frequency")
    periodic_rate = yield_rate / Decimal(bond.frequency)
    base = _ONE + periodic_rate
    total = _ZERO
    for flow in flows:
        exponent = (
            -Decimal(bond.frequency)
            * year_fraction(settlement_date, flow.payment_date, bond.day_count)
        )
        total += flow.amount * (base**exponent)
    return total


def _demand_quantity(
    price: Decimal,
    reference_price: Decimal,
    reference_quantity: Decimal,
    elasticity: Decimal,
) -> Decimal:
    if not reference_price.is_finite() or reference_price <= 0:
        raise ValueError("reference_price must be positive")
    if not reference_quantity.is_finite() or reference_quantity <= 0:
        raise ValueError("reference_quantity must be finite and positive")
    if not elasticity.is_finite():
        raise ValueError("demand elasticity must be finite")
    if elasticity > 0:
        raise ValueError("demand elasticity must be non-positive")
    if price <= 0:
        raise ValueError("price must be positive to estimate demand")
    with localcontext() as context:
        return reference_quantity * (elasticity * (price / reference_price).ln()).exp()


def price_bond(
    bond: Bond,
    settlement_date: date,
    yield_rate: Decimal,
    reference_price: Decimal,
    reference_quantity: Decimal,
    demand_elasticity: Decimal,
) -> PricingResult:
    """Price a fixed-rate bond; yield and rates are annual decimals, not percentages."""
    _validate_settlement(bond, settlement_date)
    if not yield_rate.is_finite():
        raise ValueError("yield_rate must be finite")
    schedule = coupon_schedule(bond.issue_date, bond.maturity_date, bond.frequency)
    accrued = _accrued_interest(bond, settlement_date, schedule)
    flows = _cash_flows(bond, settlement_date, schedule)
    dirty = _dirty_price(bond, settlement_date, yield_rate, flows)
    clean = dirty - accrued

    pv_weighted_time = _ZERO
    for flow in flows:
        time = year_fraction(settlement_date, flow.payment_date, bond.day_count)
        discount = (_ONE + yield_rate / Decimal(bond.frequency)) ** (
            -Decimal(bond.frequency) * time
        )
        pv_weighted_time += time * flow.amount * discount
    macaulay = pv_weighted_time / dirty if dirty else _ZERO
    modified = macaulay / (_ONE + yield_rate / Decimal(bond.frequency))
    return PricingResult(
        identifier=bond.identifier,
        settlement_date=settlement_date,
        yield_rate=yield_rate,
        accrued_interest=accrued,
        clean_price=clean,
        dirty_price=dirty,
        macaulay_duration=macaulay,
        modified_duration=modified,
        dv01=modified * dirty * _BASIS_POINT,
        demand_quantity=_demand_quantity(
            clean, reference_price, reference_quantity, demand_elasticity
        ),
    )


def solve_yield(
    bond: Bond,
    settlement_date: date,
    clean_price: Decimal,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 256,
) -> Decimal:
    """Invert clean price with a monotone bisection search."""
    _validate_settlement(bond, settlement_date)
    if clean_price <= 0 or not clean_price.is_finite():
        raise ValueError("clean_price must be finite and positive")
    if not tolerance.is_finite() or tolerance <= 0:
        raise ValueError("tolerance must be positive")
    if max_iterations <= 0:
        raise ValueError("max_iterations must be positive")
    schedule = coupon_schedule(bond.issue_date, bond.maturity_date, bond.frequency)
    accrued = _accrued_interest(bond, settlement_date, schedule)
    flows = _cash_flows(bond, settlement_date, schedule)
    target_dirty = clean_price + accrued

    low = -Decimal(bond.frequency) + Decimal("0.000001")
    high = Decimal(10)
    low_price = _dirty_price(bond, settlement_date, low, flows)
    high_price = _dirty_price(bond, settlement_date, high, flows)
    if not high_price <= target_dirty <= low_price:
        raise ValueError("clean_price is outside the supported yield search range")

    for _ in range(max_iterations):
        mid = (low + high) / 2
        mid_price = _dirty_price(bond, settlement_date, mid, flows)
        if abs(mid_price - target_dirty) <= tolerance:
            return mid
        if mid_price > target_dirty:
            low = mid
        else:
            high = mid
        if high - low <= tolerance:
            return (low + high) / 2
    raise ArithmeticError("yield solver did not converge within max_iterations")
