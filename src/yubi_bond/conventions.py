import calendar
from datetime import date
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext

from .models import DayCount

_CALCULATION_CONTEXT = Context(prec=34, rounding=ROUND_HALF_EVEN)


def add_months(anchor: date, offset: int) -> date:
    month_index = anchor.year * 12 + anchor.month - 1 + offset
    year, month_zero_based = divmod(month_index, 12)
    month = month_zero_based + 1
    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def coupon_schedule(issue_date: date, maturity_date: date, frequency: int) -> list[date]:
    months_per_period = 12 // frequency
    reverse_dates: list[date] = []
    period = 1
    while True:
        coupon_date = add_months(maturity_date, -period * months_per_period)
        if coupon_date <= issue_date:
            break
        reverse_dates.append(coupon_date)
        period += 1
    return [issue_date, *reversed(reverse_dates), maturity_date]


def year_fraction(
    start: date,
    end: date,
    convention: DayCount,
    *,
    reference_period_start: date | None = None,
    reference_period_end: date | None = None,
    frequency: int | None = None,
) -> Decimal:
    with localcontext(_CALCULATION_CONTEXT):
        return _year_fraction(
            start,
            end,
            convention,
            reference_period_start,
            reference_period_end,
            frequency,
        )


def _year_fraction(
    start: date,
    end: date,
    convention: DayCount,
    reference_period_start: date | None,
    reference_period_end: date | None,
    frequency: int | None,
) -> Decimal:
    if end < start:
        raise ValueError("end date must be on or after start date")
    if end == start:
        return Decimal(0)

    if convention is DayCount.ACT_ACT_ICMA:
        if (
            reference_period_start is None
            or reference_period_end is None
            or frequency not in {1, 2, 3, 4, 6, 12}
        ):
            raise ValueError(
                "ACT/ACT_ICMA requires a reference period and supported coupon frequency"
            )
        reference_days = (reference_period_end - reference_period_start).days
        if (
            reference_days <= 0
            or not reference_period_start <= start <= end <= reference_period_end
        ):
            raise ValueError("dates must lie within a valid ACT/ACT_ICMA reference period")
        return (
            Decimal((end - start).days)
            / Decimal(reference_days)
            / Decimal(frequency)
        )

    if any(
        value is not None
        for value in (reference_period_start, reference_period_end, frequency)
    ):
        raise ValueError("reference-period arguments are only valid for ACT/ACT_ICMA")

    if convention is DayCount.ACT_360:
        return Decimal((end - start).days) / Decimal(360)
    if convention is DayCount.ACT_365F:
        return Decimal((end - start).days) / Decimal(365)
    if convention is DayCount.THIRTY_E_360:
        start_day = min(start.day, 30)
        end_day = min(end.day, 30)
        days = (end.year - start.year) * 360 + (end.month - start.month) * 30 + end_day - start_day
        return Decimal(days) / Decimal(360)
    if convention is DayCount.THIRTY_US_360:
        start_is_february_end = (
            start.month == 2 and start.day == calendar.monthrange(start.year, start.month)[1]
        )
        end_is_february_end = (
            end.month == 2 and end.day == calendar.monthrange(end.year, end.month)[1]
        )
        start_day = 30 if start.day == 31 or start_is_february_end else start.day
        end_day = end.day
        if end_is_february_end and start_is_february_end:
            end_day = 30
        elif end_day == 31 and start_day >= 30:
            end_day = 30
        days = (
            (end.year - start.year) * 360
            + (end.month - start.month) * 30
            + end_day
            - start_day
        )
        return Decimal(days) / Decimal(360)
    if convention is DayCount.ACT_ACT_ISDA:
        total = Decimal(0)
        cursor = start
        while cursor < end:
            segment_end = (
                end if cursor.year == 9999 else min(end, date(cursor.year + 1, 1, 1))
            )
            denominator = 366 if calendar.isleap(cursor.year) else 365
            total += Decimal((segment_end - cursor).days) / Decimal(denominator)
            cursor = segment_end
        return total
    raise ValueError(f"unsupported day-count convention: {convention}")
