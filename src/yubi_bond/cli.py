import json
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .engine import price_bond
from .models import Bond, DayCount


def _decimal(value: Any, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{name} must be a decimal number") from exc
    if not result.is_finite():
        raise ValueError(f"{name} must be finite")
    return result


def run(input_path: Path) -> dict[str, str]:
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    bond_data = payload["bond"]
    market_data = payload["market"]
    bond = Bond(
        identifier=str(bond_data["identifier"]),
        issue_date=date.fromisoformat(bond_data["issue_date"]),
        maturity_date=date.fromisoformat(bond_data["maturity_date"]),
        face_value=_decimal(bond_data["face_value"], "face_value"),
        annual_coupon_rate=_decimal(bond_data["annual_coupon_rate"], "annual_coupon_rate"),
        frequency=int(bond_data["frequency"]),
        day_count=DayCount(bond_data["day_count"]),
    )
    result = price_bond(
        bond=bond,
        settlement_date=date.fromisoformat(market_data["settlement_date"]),
        yield_rate=_decimal(market_data["yield_rate"], "yield_rate"),
        reference_price=_decimal(market_data["reference_price"], "reference_price"),
        reference_quantity=_decimal(market_data["reference_quantity"], "reference_quantity"),
        demand_elasticity=_decimal(market_data["demand_elasticity"], "demand_elasticity"),
    )
    return {
        "identifier": result.identifier,
        "settlement_date": result.settlement_date.isoformat(),
        "yield_rate": str(result.yield_rate),
        "accrued_interest": str(result.accrued_interest),
        "clean_price": str(result.clean_price),
        "dirty_price": str(result.dirty_price),
        "macaulay_duration_years": str(result.macaulay_duration),
        "modified_duration_years": str(result.modified_duration),
        "dv01": str(result.dv01),
        "estimated_demand_quantity": str(result.demand_quantity),
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python -m yubi_bond.cli <input.json>", file=sys.stderr)
        return 2
    try:
        output = run(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"pricing failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
