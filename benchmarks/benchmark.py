import json
import platform
import statistics
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from yubi_bond.engine import price_bond
from yubi_bond.models import Bond, DayCount


def main() -> None:
    payload = json.loads((ROOT / "data" / "sample.json").read_text(encoding="utf-8"))
    terms, market = payload["bond"], payload["market"]
    bond = Bond(
        terms["identifier"],
        date.fromisoformat(terms["issue_date"]),
        date.fromisoformat(terms["maturity_date"]),
        Decimal(terms["face_value"]),
        Decimal(terms["annual_coupon_rate"]),
        terms["frequency"],
        DayCount(terms["day_count"]),
    )
    args = (
        bond,
        date.fromisoformat(market["settlement_date"]),
        Decimal(market["yield_rate"]),
        Decimal(market["reference_price"]),
        Decimal(market["reference_quantity"]),
        Decimal(market["demand_elasticity"]),
    )
    for _ in range(100):
        price_bond(*args)

    durations = []
    for _ in range(5000):
        start = time.perf_counter_ns()
        price_bond(*args)
        durations.append(time.perf_counter_ns() - start)
    ordered = sorted(durations)
    p95 = ordered[int(0.95 * (len(ordered) - 1))]
    print(f"Python: {platform.python_version()}")
    print(f"Platform: {platform.platform()}")
    print(f"Processor: {platform.processor() or 'not reported'}")
    print("Workload: 5,000 warm in-process single-bond prices; sample terms")
    print(f"Latency p50: {statistics.median(ordered):.0f} ns")
    print(f"Latency p95: {p95} ns")
    print(f"Throughput: {1e9 / statistics.mean(ordered):.0f} prices/s (single-thread estimate)")


if __name__ == "__main__":
    main()
