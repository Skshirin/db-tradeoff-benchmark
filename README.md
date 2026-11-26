# MySQL vs MongoDB: three-way design benchmark (IPR prototype)

Prototype for *Performance and Architectural Trade-offs in Relational and Document Databases:
A Three-Way Comparative Analysis of MySQL and MongoDB* (Ponnala Tarun Chary).

It compares one e-commerce model implemented three ways - **MySQL 8.4 normalised**,
**MongoDB 8 referenced** and **MongoDB 8 embedded** - on seven identical operations, using
real Amazon Reviews'23 purchase data, an open-loop load generator with HdrHistogram latencies,
and non-parametric statistics.

* What is built and what is still pending: **[docs/STATUS.md](docs/STATUS.md)**
* Exact configuration, operation semantics, index parity and durability alignment: **[docs/SPEC.md](docs/SPEC.md)**

## Layout

```
docker/            docker-compose.yml (MySQL 8.4, MongoDB 8.0 rs0, optional Prometheus+cAdvisor), prometheus.yml
scripts/           download_data.py              - Amazon Reviews'23 raw files (5 categories)
bench/
  preprocess.py    raw JSONL -> data/processed/*.parquet (verified purchases -> orders, text dropped)
  generator.py     seeded scale tiers baseline / medium / enterprise -> data/tiers/<tier>/
  designs/         mysql_normalised.py, mongo_referenced.py, mongo_embedded.py (+ _mongo_common.py)
  workload.py      read_heavy / balanced / write_heavy mixes with data-driven skew
  harness.py       open-loop Poisson harness, HdrHistogram, write amplification, docker stats, RAPL
  telemetry.py     docker stats sampler, RAPL reader
  plans.py         EXPLAIN ANALYZE / explain("executionStats") capture + storage metrics
  run_grid.py      grid runner (one engine at a time, fresh load per block, resumable) and capacity probe
  analyse.py       aggregation, Kruskal-Wallis, Dunn-Holm, Cliff's delta, bootstrap CIs, report.md
  plots.py         p50 / p99 latency figures
tests/             test_equivalence.py + test_harness.py (need both DBs), test_units.py (no DB)
results/           plans/ (baseline, medium, enterprise), full/ (162 runs, storage, analysis), pilot/, logs/
docs/              SPEC.md, STATUS.md
```

## Setup

The package includes `data/processed/` and `data/tiers/` (about 50 MB), so steps 1a-1b can be
skipped; only `data/raw/` (1.1 GB) is left out and is re-downloaded by step 1a.

Requirements: Docker with Compose v2, Python 3.11+ (tested 3.11, 3.12, 3.13), about 3 GB free disk
(raw data 1.1 GB).

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# 1. data (preprocessing took about 20 s here)
python scripts/download_data.py                     # 1a -> data/raw/raw/{meta,review}_categories/
python -m bench.preprocess                          # 1b -> data/processed/
python -m bench.generator                           # -> data/tiers/{baseline,medium,enterprise}/

# 2. databases (same CPU/memory/cache limits; Mongo initiates its replica set via the healthcheck)
docker compose -f docker/docker-compose.yml up -d --wait mysql mongo
```

Ports: MySQL `127.0.0.1:33061` (root / bench, database `shop`), MongoDB `127.0.0.1:27018`.
Override with `MYSQL_PORT`, `MONGO_PORT`, or the limits with `DB_CPUS`, `DB_MEM`, `DB_CACHE`,
`MONGO_CACHE_GB`.

## Run

```bash
# tests
python -m pytest tests/test_units.py -q             # no database needed
python -m pytest tests -q                           # equivalence tests need both containers up

# query plans (loads tiers into all three designs and records explain plans + storage footprint)
python -m bench.plans --tier baseline               # -> results/plans/baseline/
python -m bench.plans --tier medium                 # -> results/plans/medium/
python -m bench.plans --tier enterprise             # -> results/plans/enterprise/

# one run
python -m bench.harness --design embedded --tier baseline --mix balanced \
    --clients 32 --rate 200 --duration 30 --warmup 10 --load --out results/one.json

# capacity probe (steps the offered load until p99 > 200 ms or throughput < 95 % of target)
python -m bench.run_grid --grid pilot --probe --tiers medium --mixes read_heavy write_heavy --clients 32

# full production grid (all 3 designs, 3 tiers, 3 mixes, 3 client levels, 2 reps = 162 runs)
python -m bench.run_grid --grid full --tiers baseline medium enterprise --clients 8 32 128 --reps 2 \
    --rate 200 --duration 20 --warmup 5
python -m bench.analyse --grid full                 # -> results/full/analysis/report.md + CSVs
python -m bench.plots --grid full                   # -> results/full/analysis/p50_by_clients.png, p99_by_clients.png
```

## Key Benchmark Findings (Full Production Run)

* **162 runs across all 81 configurations**, 24/24 unit, equivalence, and harness tests passing (`results/logs/pytest_final.log`).
* **MongoDB Referenced Scaling Ceiling**: At 200 ops/s on the Enterprise tier (200k orders), `top_sellers` requires a median **1,154 ms** (vs 397 ms on medium) due to `$lookup` unindexed aggregation across order lines, and multi-document transactions push CPU to saturation (>90%) in write-heavy and balanced mixes. Under write-heavy load, referenced p50 degrades to 8.8–26.2 s and throughput drops to 23.9–129 ops/s.
* **MySQL Normalised High Concurrency & Large Scale Stability**: In the enterprise tier, MySQL maintains sub-10 ms p50 across all mixes (1.75 ms read-heavy, 5.6–12.1 ms balanced, 8.0–8.5 ms write-heavy), with `top_sellers` remaining constant at ~28.7 ms (B+Tree index lookup + group by).
* **MongoDB Embedded Performance**: Single-entity reads and aggregations remain fastest on Embedded (`read_order` ~2.19 ms, `top_sellers` 20.1 ms on enterprise). In balanced mixes, embedded achieves sub-5.2 ms p50. Under write-heavy loads, non-atomic price propagation and single-document updates maintain ~180–194 ops/s throughput.
* **Storage Footprint Trade-off**:
  - Baseline (10k orders): MySQL 16.6 MiB | Referenced 14.5 MiB | Embedded 16.4 MiB
  - Medium (50k orders): MySQL 30.7 MiB | Referenced 28.5 MiB | Embedded 34.8 MiB
  - Enterprise (200k orders): MySQL 73.7 MiB | Referenced 76.7 MiB | Embedded 95.6 MiB
  Embedded trades storage space (+29.7% over MySQL) to achieve zero-join denormalized read throughput. Referenced incurs high index overhead (51.4 MiB index vs 25.2 MiB data on enterprise).
* Full report and analysis tables: `results/full/analysis/report.md`; architectural discussion: `docs/STATUS.md`.
