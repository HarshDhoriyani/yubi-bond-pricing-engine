import platform
import statistics
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from yubi_bond.conventions import add_months, coupon_schedule
from yubi_bond.engine import price_bond
from yubi_bond.models import Bond, DayCount


def build_workload(size: int = 1000):
    issue_date = date(2025, 1, 31)
    settlement_date = date(2025, 4, 15)
    frequencies = (1, 2, 4, 6, 12)
    conventions = tuple(DayCount)
    workload = []

    for index in range(size):
        frequency = frequencies[index % len(frequencies)]
        maturity_date = add_months(issue_date, 12 * (2 + index % 19))
        bond = Bond(
            identifier=f"SYN-{index:04d}",
            issue_date=issue_date,
            maturity_date=maturity_date,
            face_value=Decimal(100 + (index % 10) * 100),
            annual_coupon_rate=Decimal(20 + index % 81) / Decimal(1000),
            frequency=frequency,
            day_count=conventions[index % len(conventions)],
        )
        yield_rate = Decimal(25 + index % 51) / Decimal(1000)
        workload.append(
            (
                bond,
                settlement_date,
                yield_rate,
                Decimal(100),
                Decimal(1000),
                Decimal("-1.4"),
            )
        )
    return workload


def main() -> None:
    workload = build_workload()
    flow_counts = [
        sum(
            payment_date > args[1]
            for payment_date in coupon_schedule(
                args[0].issue_date, args[0].maturity_date, args[0].frequency
            )[1:]
        )
        for args in workload
    ]

    for args in workload[:100]:
        price_bond(*args)

    durations = []
    for args in workload * 5:
        start = time.perf_counter_ns()
        price_bond(*args)
        durations.append(time.perf_counter_ns() - start)
    ordered = sorted(durations)
    p95 = ordered[int(0.95 * (len(ordered) - 1))]
    print(f"Python: {platform.python_version()}")
    print(f"Platform: {platform.platform()}")
    print(f"Processor: {platform.processor() or 'not reported'}")
    print(
        "Workload: 5,000 measured in-process prices across 1,000 synthetic bonds "
        "after 100 warm-up prices; 2-20 year maturities, 1/2/4/6/12 frequencies, "
        "five day counts"
    )
    print(
        f"Remaining coupon flows per bond: min {min(flow_counts)}, "
        f"mean {statistics.mean(flow_counts):.1f}, max {max(flow_counts)}"
    )
    print(f"Latency p50: {statistics.median(ordered):.0f} ns")
    print(f"Latency p95: {p95} ns")
    print(f"Throughput: {1e9 / statistics.mean(ordered):.0f} prices/s (single-thread estimate)")


if __name__ == "__main__":
    main()
