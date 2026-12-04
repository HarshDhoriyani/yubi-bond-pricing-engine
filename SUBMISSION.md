# Problem 1 — High-Precision Bond Pricing Engine

**Candidate Name:** Harsh Dhoriyani  
**Institution & Roll Identifier:** VIT | 23BAI10382  
**GitHub Repository Link:** https://github.com/HarshDhoriyani/yubi-bond-pricing-engine  
**Target Commit Hash:** `39842b88ee17f92614673c1ed3b0dc8746266ad1`

## 1. Problem Definition

Price a fixed-rate bond deterministically from its terms, settlement date, and
market yield. Respect coupon scheduling, day-count convention, accrued interest,
and report price sensitivity plus a demand estimate. This submission supports
fixed-rate bullet bonds; it does not claim coverage of every market convention.

## 2. Solution Approach with use case

An evaluator supplies a bond and market quote as JSON. The CLI validates the
input, creates the coupon schedule, discounts remaining cash flows, and emits
clean/dirty price, accrued interest, duration, DV01, and estimated demand. The
constant-elasticity demand curve supports scenario analysis without a lookup
table. Decimal arithmetic and a pure-Python implementation trade some raw
throughput for reproducibility and auditability.

## 3. User Interface

No graphical UI is applicable. The single-command JSON CLI is suitable for
automated evaluation and integration.

## 4. System Architecture & Technical Approach

For cash flow $C_i$ paid at $t_i$ years after settlement, dirty price is
$P_{\mathrm{dirty}}=\sum_i C_i(1+y/f)^{-f t_i}$, where $y$ is annual nominal
yield and $f$ is coupon frequency. Clean price is dirty price less accrued
interest. The constant-elasticity estimate is
$Q(P)=Q_r(P/P_r)^\epsilon$, for positive
prices and non-positive elasticity. A monotone bisection solver inverts clean
price to yield. Immutable dataclasses, `Decimal`, and standard-library date
arithmetic avoid binary-float money calculations and external dependency drift.
Supported day counts: ACT/ACT ISDA, ACT/360, ACT/365F, and 30E/360.

## 5. Invariants, Concurrency & Edge Conditions

Inputs reject invalid dates, non-positive face value, unsupported frequency,
invalid compounding base, and invalid demand parameters. Settlement is on/after
issue and before maturity. Cash flows after settlement only are discounted;
clean + accrued equals dirty; price decreases as yield rises; demand is positive
for positive price. Coupon dates are generated from the maturity anchor to avoid
month-end drift. Tests cover leap-year ACT/ACT, month-end schedules, coupon-date
accrual, price/yield round trip, monotonicity, invalid settlement/yield/demand,
and out-of-range inversion. Pricing is stateless and safe to call concurrently;
the CLI itself is single-process.

## 6. Empirical Benchmarks & Performance Metrics

The benchmark ran 5,000 warm in-process prices for the synthetic USD 100 face,
5% semiannual bullet sample (ACT/ACT ISDA; 4.75% yield): p50 1.110 ms, p95
2.212 ms, estimated single-thread throughput 780 prices/s. Environment:
Python 3.12.3 on Windows 11 build 26300, Intel64 Family 6 Model 140. This is a
machine-specific microbenchmark, not a portable SLA. Re-run
`python benchmarks/benchmark.py` on the reviewer machine. No live market or
execution data is used; do not interpret the sample as investment advice.

## 7. Trade-Off Analysis & Scalability Limits

Decimal and explicit per-flow discounting prioritize deterministic auditability
over vectorized speed. Work per instrument scales linearly with remaining coupon
count; the yield solver repeats that valuation up to its iteration cap. At 10×
instrument throughput, parallelize across instruments and batch market-data
reads; profile first. A shared cache for immutable schedules and a separately
validated native/vectorized pricing kernel are later options. This prototype
omits production calendars, settlement/ex-coupon adjustments, credit curves,
and streaming market-data controls.

## 8. AI Assistance Audit Log

Development used Copilot SDK in VS Code; the underlying model identifier is not
exposed in this environment. No third-party library or generated market data was
used. An initial generated test incorrectly expected 30E/360 to count
2024-01-30 through 2024-02-29 as 30 days; checking the convention showed the
correct fraction is 29/360, and the test was fixed. An initial demand test also
compared identical prices, so it did not test elasticity; it now varies yield
and verifies that demand falls when price rises under negative elasticity.
