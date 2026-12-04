# Yubi Bond Pricing Engine

Problem 1 implementation: deterministic pricing of fixed-rate bonds using Python's
`Decimal` arithmetic and the standard library only. There are no third-party
runtime or test dependencies.

## Run end-to-end

From the project root, build the pinned container and run the sample end-to-end:

```powershell
.\run.ps1
```

This single command builds the image and prints JSON for `data/sample.json`.
No Python packages are installed; the first Docker build pulls the pinned base
image if it is not already cached.
To run locally without Docker, with Python 3.12.3:

```powershell
$env:PYTHONPATH = "src"; python -m yubi_bond.cli data/sample.json
```

Run the automated unit, edge-case, and invariant suite:

```powershell
$env:PYTHONPATH = "src"; python -m unittest discover -s tests -v
```

For a reproducible warm-call microbenchmark (5,000 single-bond prices):

```powershell
python benchmarks/benchmark.py
```

## Execution flow

1. Parse and validate the instrument and market input from JSON.
2. Generate maturity-anchored coupon dates, including a short/long first stub.
3. Calculate accrued interest and coupon/principal cash flows under the selected
   day-count convention.
4. Discount post-settlement flows using annual nominal yield compounded at the
   coupon frequency; report clean/dirty price, duration, DV01 and demand.
5. Emit JSON suitable for piping into downstream evaluation.

## Input conventions

Rates and yields are annual decimals (`0.05` means 5%). The supported day counts
are `ACT/ACT_ISDA`, `ACT/360`, `ACT/365F`, and `30E/360`. Coupon amounts are
face value × annual coupon rate × the selected convention's fraction over each
coupon period, which also defines stub coupons and accrued interest. The
constant-elasticity demand model is
$Q(P) = Q_{\mathrm{ref}}\left(\frac{P}{P_{\mathrm{ref}}}\right)^\epsilon$;
reference price and quantity must be
positive; elasticity must be non-positive. The CLI reports estimated demand,
not an execution or profit guarantee.

## Architecture and limitations

`models.py` owns immutable validated inputs/results; `conventions.py` owns
calendar schedules and day counts; `engine.py` owns cash-flow valuation, risk
metrics, and yield inversion; `cli.py` is the JSON boundary. Coupon dates are
anchored to maturity (not iteratively rolled), avoiding end-of-month drift.
Pricing and yield solving use `Decimal`; schedule generation is O(number of
coupon periods), pricing O(number of remaining cash flows), and yield inversion
O(cash flows × iterations). This is a transparent single-instrument reference
engine, not a production market-data service. At 10× throughput, batch
parallelism across independent instruments is the first scaling step; profile
before considering native/vectorized arithmetic. Calendars, business-day
adjustment, ex-coupon rules, floating/step-up coupons, calls, taxes, and market
data ingestion are not implemented.

Container and interpreter pins are in `Dockerfile` and `pyproject.toml`.
Submission identity, repository URL, and final commit SHA are intentionally
marked pending in `SUBMISSION.md` where they were not supplied.
