from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from functools import lru_cache

from .conventions import add_months, coupon_schedule, year_fraction
from .models import Bond, DayCount, PricingResult

_ONE = Decimal(1)
_ZERO = Decimal(0)
_BASIS_POINT = Decimal("0.0001")
_PRICING_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True, slots=True)
class _CashFlow:
    payment_date: date
    amount: Decimal
    time_from_settlement: Decimal


@dataclass(frozen=True, slots=True)
class _CouponPeriod:
    start_date: date
    end_date: date
    reference_start_date: date
    coupon_amount: Decimal


def _validate_settlement(bond: Bond, settlement_date: date) -> None:
    if not bond.issue_date <= settlement_date < bond.maturity_date:
        raise ValueError("settlement_date must be on/after issue and before maturity")


def _period_year_fraction(
    bond: Bond,
    start_date: date,
    end_date: date,
    reference_start_date: date,
    reference_end_date: date,
) -> Decimal:
    if bond.day_count is DayCount.ACT_ACT_ICMA:
        return year_fraction(
            start_date,
            end_date,
            bond.day_count,
            reference_period_start=reference_start_date,
            reference_period_end=reference_end_date,
            frequency=bond.frequency,
        )
    return year_fraction(start_date, end_date, bond.day_count)


@lru_cache(maxsize=2048)
def _coupon_periods(bond: Bond) -> tuple[_CouponPeriod, ...]:
    schedule = coupon_schedule(bond.issue_date, bond.maturity_date, bond.frequency)
    months_per_period = 12 // bond.frequency
    return tuple(
        _CouponPeriod(
            start_date=start,
            end_date=end,
            reference_start_date=add_months(end, -months_per_period),
            coupon_amount=(
                bond.face_value
                * bond.annual_coupon_rate
                * _period_year_fraction(
                    bond,
                    start,
                    end,
                    add_months(end, -months_per_period),
                    end,
                )
            ),
        )
        for start, end in zip(schedule, schedule[1:])
    )


def _accrued_interest(
    bond: Bond,
    settlement_date: date,
    periods: tuple[_CouponPeriod, ...],
) -> Decimal:
    for period in periods:
        if period.start_date <= settlement_date < period.end_date:
            return (
                bond.face_value
                * bond.annual_coupon_rate
                * _period_year_fraction(
                    bond,
                    period.start_date,
                    settlement_date,
                    period.reference_start_date,
                    period.end_date,
                )
            )
    raise ValueError("settlement_date is outside the coupon schedule")


def _time_from_settlement(
    bond: Bond,
    settlement_date: date,
    payment_date: date,
    periods: tuple[_CouponPeriod, ...],
) -> Decimal:
    if bond.day_count is not DayCount.ACT_ACT_ICMA:
        return year_fraction(settlement_date, payment_date, bond.day_count)

    elapsed = _ZERO
    for period in periods:
        segment_start = max(settlement_date, period.start_date)
        segment_end = min(payment_date, period.end_date)
        if segment_start < segment_end:
            elapsed += _period_year_fraction(
                bond,
                segment_start,
                segment_end,
                period.reference_start_date,
                period.end_date,
            )
        if period.end_date >= payment_date:
            break
    return elapsed


@lru_cache(maxsize=4096)
def _cash_flows(bond: Bond, settlement_date: date) -> tuple[_CashFlow, ...]:
    periods = _coupon_periods(bond)
    flows = tuple(
        _CashFlow(
            payment_date=period.end_date,
            amount=period.coupon_amount
            + (bond.face_value if period.end_date == bond.maturity_date else _ZERO),
            time_from_settlement=_time_from_settlement(
                bond, settlement_date, period.end_date, periods
            ),
        )
        for period in periods
        if period.end_date > settlement_date
    )
    if not flows:
        raise ValueError("bond has no cash flows after settlement")
    return flows


def _dirty_price(
    bond: Bond,
    yield_rate: Decimal,
    flows: tuple[_CashFlow, ...],
) -> Decimal:
    if yield_rate <= -Decimal(bond.frequency):
        raise ValueError("yield_rate must be greater than negative coupon frequency")
    periodic_rate = yield_rate / Decimal(bond.frequency)
    base = _ONE + periodic_rate
    total = _ZERO
    for flow in flows:
        exponent = -Decimal(bond.frequency) * flow.time_from_settlement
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


def _price_bond(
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
    periods = _coupon_periods(bond)
    accrued = _accrued_interest(bond, settlement_date, periods)
    flows = _cash_flows(bond, settlement_date)
    dirty = _dirty_price(bond, yield_rate, flows)
    clean = dirty - accrued

    pv_weighted_time = _ZERO
    for flow in flows:
        time = flow.time_from_settlement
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


def price_bond(
    bond: Bond,
    settlement_date: date,
    yield_rate: Decimal,
    reference_price: Decimal,
    reference_quantity: Decimal,
    demand_elasticity: Decimal,
) -> PricingResult:
    """Price a fixed-rate bond with a fixed 34-digit decimal context."""
    with localcontext(_PRICING_CONTEXT):
        return _price_bond(
            bond,
            settlement_date,
            yield_rate,
            reference_price,
            reference_quantity,
            demand_elasticity,
        )


def _solve_yield(
    bond: Bond,
    settlement_date: date,
    clean_price: Decimal,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 256,
) -> Decimal:
    """Invert clean price with a monotone bisection search."""
    _validate_settlement(bond, settlement_date)
    if not clean_price.is_finite() or clean_price <= 0:
        raise ValueError("clean_price must be finite and positive")
    if not tolerance.is_finite() or tolerance <= 0:
        raise ValueError("tolerance must be positive")
    if max_iterations <= 0:
        raise ValueError("max_iterations must be positive")
    periods = _coupon_periods(bond)
    accrued = _accrued_interest(bond, settlement_date, periods)
    flows = _cash_flows(bond, settlement_date)
    target_dirty = clean_price + accrued

    low = -Decimal(bond.frequency) + Decimal("0.000001")
    high = Decimal(10)
    low_price = _dirty_price(bond, low, flows)
    high_price = _dirty_price(bond, high, flows)
    if not high_price <= target_dirty <= low_price:
        raise ValueError("clean_price is outside the supported yield search range")

    for _ in range(max_iterations):
        mid = (low + high) / 2
        mid_price = _dirty_price(bond, mid, flows)
        if abs(mid_price - target_dirty) <= tolerance:
            return mid
        if mid_price > target_dirty:
            low = mid
        else:
            high = mid
        if high - low <= tolerance:
            return (low + high) / 2
    raise ArithmeticError("yield solver did not converge within max_iterations")


def solve_yield(
    bond: Bond,
    settlement_date: date,
    clean_price: Decimal,
    tolerance: Decimal = Decimal("1e-12"),
    max_iterations: int = 256,
) -> Decimal:
    """Invert clean price using the same fixed decimal precision as pricing."""
    with localcontext(_PRICING_CONTEXT):
        return _solve_yield(bond, settlement_date, clean_price, tolerance, max_iterations)
