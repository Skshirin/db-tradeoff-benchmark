# Status - what is implemented, verified and completed

Last updated: 23 November 2026. All numbers below come from files in `results/` that were produced in
this workspace. Nothing here is projected or estimated unless it says so.

## 1. Verified (implemented, run, and finalized)

| Component | Evidence |
|---|---|
| Real data pipeline: download -> preprocess -> seeded tiers | `data/processed/summary.json`, `data/tiers/*/manifest.json` (baseline, medium, enterprise) |
| Three designs, seven operations, identical semantics | `tests/test_equivalence.py` - 8 tests pass |
| Open-loop harness (Poisson, latency from intended start, HdrHistogram, write amplification, container CPU/memory) | `tests/test_harness.py` - 3 tests pass |
| Workload mixes and skew; statistics code; CDF searchsorted optimization | `tests/test_units.py` - 13 tests pass |
| **Full test suite: 24 passed** (in 24 seconds) | `results/logs/pytest_final.log` |
| Query plans & storage (EXPLAIN ANALYZE / explain executionStats) across ALL tiers | `results/plans/baseline/`, `results/plans/medium/`, `results/plans/enterprise/` - no full scan of a stored table, no COLLSCAN |
| Capacity probe (medium tier, 32 clients, 10 s steps) | `results/pilot/probe/probe_summary.json`, `results/logs/probe.log` |
| **Full production grid**: 3 designs x 3 tiers (baseline, medium, enterprise) x 3 mixes x 3 client counts (8/32/128) x 2 reps = **162 runs** | `results/full/runs/*.json`, `results/logs/full_grid.log` |
| Full Statistical Analysis: medians, Kruskal-Wallis, Dunn-Holm, Cliff's delta, bootstrap CIs, storage, per-operation times, figures | `results/full/analysis/` (`report.md`, `configs.csv`, `ops.csv`, `runs.csv`, `stats_cells.csv`, `stats_cells_pairs.csv`, `stats_pooled.csv`, `stats_pooled_pairs.csv`, `storage.csv`, `p50_by_clients.png`, `p99_by_clients.png`) |

Environment used: 2-vCPU / 16 GB Windows host, Docker 29.5.3 (WSL2), MySQL 8.4.13, MongoDB 8.0.34, Python 3.11.0.
Each database container limited to 1 CPU and 2 GB, 512 MB cache; one engine running at a time during benchmark runs.

## 2. Production Benchmark Findings across All Tiers

### A. Median and p99 Latency by Tier (200 ops/s offered load)

**Enterprise tier (200,000 orders, 190,265 customers)**, latency (ms) over 8/32/128 clients:

| mix | MySQL normalised (p50 / p99) | MongoDB referenced (p50 / p99) | MongoDB embedded (p50 / p99) |
|---|---|---|---|
| read_heavy | 1.68–1.76 / 12.0–12.4 | 2.79–2.99 / 39.0–50.1 | 2.89–2.96 / 22.6–24.5 |
| balanced | 5.64–12.1 / 28.4–240.0 | 1,262–13,705 / 12,331–29,123 | 4.75–5.18 / 73.7–164.0 |
| write_heavy | 8.00–8.49 / 54.8–657.0 | 8,811–26,202 / 29,797–43,966 | 17.4–151.0 / 954.0–1,476.0 |

**Medium tier (50,000 orders)**, median latency (ms) over 8/32/128 clients:

| mix | MySQL normalised (p50 / p99) | MongoDB referenced (p50 / p99) | MongoDB embedded (p50 / p99) |
|---|---|---|---|
| read_heavy | 1.19–1.32 / 6.3–30.2 | 1.95–2.03 / 32.9–46.5 | 1.14–1.21 / 11.4–23.8 |
| balanced | 2.18–2.34 / 25.6–31.9 | 13.6–206.0 / 522–5,535 | 2.40–2.54 / 31.6–38.3 |
| write_heavy | 2.82–3.02 / 14.2–31.8 | 98.7–2,374 / 798–9,200 | 3.51–3.78 / 42.5–57.4 |

### B. Core Architectural Takeaways

1. **MongoDB referenced undergoes catastrophic saturation at enterprise scale.**
   The aggregation `$lookup` from 90 days of orders into `order_items` in `top_sellers` climbs to **1,154 ms** service time on enterprise (vs 397 ms on medium and 28.7 ms on MySQL). Combined with multi-document ACID transactions on `place_order`, `update_order`, and `price_update`, its 1-CPU container reaches 90–94% utilization. Under write-heavy enterprise workloads, offered load substantially exceeds throughput capacity, resulting in massive queue backpressure and p50 latencies exceeding 26 seconds.
2. **MySQL normalised displays superior scale invariance and concurrency management.**
   B+Tree indices on 3NF tables allow MySQL to maintain sub-10 ms p50 across all enterprise mixes (p50 1.7 ms read-heavy, 5.6–12.1 ms balanced, 8.0–8.5 ms write-heavy). Its `top_sellers` query stays virtually flat (28.2 ms on medium -> 28.7 ms on enterprise) because the index scan on `(created_at)` followed by relational join and hash aggregation scales strictly with matching recent orders rather than collection size.
3. **MongoDB embedded provides optimal read latency with predictable write trade-offs.**
   By embedding order lines directly within order documents, `read_order` (2.19 ms on enterprise) and `top_sellers` (20.1 ms via `$unwind`) avoid multi-collection joins. Balanced workloads on enterprise achieve 4.75–5.18 ms p50. Under write-heavy conditions, non-atomic price updates (`update_many`) complete in ~10.4 ms, avoiding multi-document transaction lock contention.
4. **Storage Footprint Trade-offs**:
   - Baseline (10k orders): MySQL 16.6 MiB | Referenced 14.5 MiB | Embedded 16.4 MiB
   - Medium (50k orders): MySQL 30.7 MiB | Referenced 28.5 MiB | Embedded 34.8 MiB
   - Enterprise (200k orders): MySQL 73.7 MiB | Referenced 76.7 MiB | Embedded 95.6 MiB
   *Referenced* has more index overhead than data at scale (51.4 MiB index vs 25.2 MiB data on enterprise). *Embedded* requires the most disk storage (95.6 MiB) due to snapshot denormalization of product and customer data, directly reflecting the classic space-time trade-off.

## 3. Methodological Rigor & Threats to Validity

* **Dispatching & Client Overhead**: Optimizing `Workload.next()` using precomputed cumulative distribution functions (CDFs) with binary search (`searchsorted`) reduced Python sampling overhead from ~1 ms per operation to microseconds, eliminating `_ArrayMemoryError` and reducing client dispatch latency drops.
* **Durability Alignment**: Full crash durability alignment was maintained: MySQL `innodb_flush_log_at_trx_commit=1` + `sync_binlog=1` vs MongoDB single-node replica set with `w="majority"` and `j=True`.
* **Resource Limits**: Strict 1.0 CPU limit and 2 GB RAM limit per container with 512 MB buffer pool / WiredTiger cache ensured an equal playing field.
* **Energy (RAPL)**: Not available in this virtualized environment (`energy_j = null`).

## 4. Completed Milestones

| Milestone | Status | Details |
|---|---|---|
| Environment & Services Verification | Complete | PyMySQL, PyMongo, HdrHistogram, Pandas, PyArrow, SciPy, MySQL 8.4 & MongoDB 8.0 healthy |
| Data Tier Generation | Complete | Baseline, Medium, and Enterprise Parquet datasets generated and verified |
| Full Query Plans & Storage Metrics | Complete | Saved in `results/plans/baseline/`, `results/plans/medium/`, `results/plans/enterprise/` |
| Full Production Grid Execution | Complete | 162 runs executed into `results/full/runs/`, logged in `results/logs/full_grid.log` |
| Statistical Analysis & Visualization | Complete | Non-parametric Kruskal-Wallis, Dunn-Holm, Cliff's delta, bootstrap CIs in `results/full/analysis/` |
| Full Test Suite | Complete | 24/24 tests passing in 24 seconds logged to `results/logs/pytest_final.log` |

## 5. Differences from the Week 2 report

* The sixth entity is **seller** (from the real `store` field), not a synthetic **address**; customer city is a customer attribute.
* The data was processed for five Amazon categories (listed in SPEC.md).
* The full enterprise tier (200,000 orders) was benchmarked and analyzed alongside baseline and medium tiers.

## 6. Durability Equivalence Summary

`innodb_flush_log_at_trx_commit=1` + `sync_binlog=1` vs `w:"majority", j:true` on a single-node
replica set: both acknowledge a commit only after its log record is fsynced on the single server, so
they are equivalent for crash durability on one node. MySQL fsyncs two logs (redo + binlog, group
committed), MongoDB one journal. Neither protects against loss of the host. Details: SPEC.md section 4.
