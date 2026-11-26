# Project Walkthrough & Presentation Guide: Three-Way Database Architecture Benchmark

> **Author**: Tharun Chary Ponnala  
> **Project**: Comparative Benchmark of Three Database Architectures (MySQL 8.4 Normalised vs. MongoDB 8.0 Referenced vs. MongoDB 8.0 Embedded)  
> **Target Audience**: Supervisor, Professor, Technical Review Board (5–10 Minute Presentation)

---

## 1. Project Overview & Problem Statement

### The Core Research Question
When building an e-commerce or transactional data system, architects frequently face the dilemma of schema design across relational and document databases:
- **MySQL Normalised (Relational 3NF)**: Separates data cleanly across tables (`customers`, `orders`, `order_items`, `products`). Guarantees ACID transactions, avoids data redundancy, but requires multi-table relational joins (`JOIN`) to reconstruct business entities.
- **MongoDB Referenced (Normalized Documents)**: Splits data across collections (`customers`, `orders`, `order_items`, `products`) connected via `ObjectId` / Foreign IDs. Eliminates document bloat, but requires `$lookup` aggregation pipelines or multi-round-trip application-level joins.
- **MongoDB Embedded (Denormalized Documents)**: Denormalizes line items (`items: [...]`) directly inside parent `orders` documents. Eliminates joins entirely for order reads, but introduces document growth, write amplification, and denormalized update challenges.

### Why This Research Matters
Many benchmarks compare databases unfairly by testing different query semantics, unindexed tables, or toy datasets. This project provides a **statistically rigorous, mathematically equivalent, multi-tier empirical evaluation** across:
1. **Identical business semantics**: Proved via a 24-test suite that all three architectures return identical data for all read and write queries.
2. **Open-loop Poisson arrival model**: Avoids closed-loop throughput inflation by dispatching queries at an offered arrival rate ($\lambda = 200\text{ ops/s}$) regardless of server queueing.
3. **Realistic Zipfian skew & scale**: Tests baseline ($10\text{k}$ orders), medium ($50\text{k}$ orders), and enterprise ($190\text{k}$ orders) datasets with Pareto power-law distributions on active customers and popular products.

---

## 2. Complete File & Folder Map

```
db-tradeoff-benchmark/
├── README.md                     # High-level research summary & benchmark findings
├── SETUP_GUIDE.md                # Environment setup, container orchestration, & test instructions
├── PROJECT_WALKTHROUGH.md        # This supervisor presentation guide
├── requirements.txt              # Standard Python dependencies (3.12 / 3.13)
├── requirements-py311.txt        # Compatibility dependencies for Python 3.11 (pinned numpy/scipy)
├── p50_by_clients.png            # Chart: Median latency vs. client concurrency
├── p99_by_clients.png            # Chart: 99th percentile tail latency vs. client concurrency
│
├── bench/                        # Core Benchmark & Evaluation Engine
│   ├── config.py                 # DB connection configs, port mappings (MySQL 33061, Mongo 27018)
│   ├── generator.py              # Zipfian/Pareto synthetic data generator & parquet loader
│   ├── preprocess.py             # Preprocessing & tier parquet generator
│   ├── workload.py               # 7 benchmark operations, transaction mixes, & arrival scheduler
│   ├── harness.py                # Multi-threaded open-loop client worker pool & HdrHistogram metrics
│   ├── run_grid.py               # Grid orchestrator (162 production runs across all designs/tiers/mixes)
│   ├── plans.py                  # EXPLAIN / EXPLAIN ANALYZE execution plan capture & storage profiler
│   ├── analyse.py                # Statistical inference (Mann-Whitney U, Cliff's Delta, Holm, bootstrap CI)
│   ├── plots.py                  # Matplotlib chart generator (p50/p99 vs concurrency & storage)
│   ├── telemetry.py              # System CPU, memory, engine disk bytes written, & energy monitors
│   └── designs/                  # Database Design Adapters (Clean Abstract Interfaces)
│       ├── __init__.py           # Factory loader (`get_design("normalised" | "referenced" | "embedded")`)
│       ├── mysql_normalised.py   # MySQL 3NF schema, DDL, B-trees, connection pools, and queries
│       ├── _mongo_common.py      # Shared MongoDB connection pool & collection initialization
│       ├── mongo_referenced.py   # Mongo 4-collection schema with $lookup pipelines
│       └── mongo_embedded.py     # Mongo denormalized schema with embedded subdocument arrays
│
├── data/                         # Data Storage & Synthesized Datasets
│   ├── raw/                      # Downloaded source datasets (gitignored)
│   ├── processed/                # Preprocessed intermediate data & summary metadata
│   └── tiers/                    # Parquet datasets for all 3 benchmark tiers
│       ├── baseline/             # 10,000 orders (~10 MB, manifest.json)
│       ├── medium/               # 50,000 orders (~50 MB, manifest.json)
│       └── enterprise/           # 190,265 orders (~190 MB, manifest.json)
│
├── docker/                       # Infrastructure as Code
│   ├── docker-compose.yml        # Multi-container orchestration: MySQL 8.4, Mongo 8.0 rs0, Prometheus
│   └── prometheus.yml            # Prometheus metrics scraping configuration
│
├── docs/                         # Specification & Engineering Audit
│   ├── SPEC.md                   # Full academic specification: data generation, queries, metrics
│   └── STATUS.md                 # Production validation audit, test logs, and phase completion checklist
│
├── results/                      # Empirical Benchmark Artifacts
│   ├── full/                     # Production 162-run benchmark grid
│   │   ├── runs/                 # 162 raw JSON run logs with HdrHistogram payloads
│   │   └── analysis/             # Statistical tables:
│   │       ├── configs.csv       # Tested configuration grid matrix
│   │       ├── ops.csv           # Per-operation latency statistics
│   │       ├── runs.csv          # High-level run metrics (throughput, CPU, latency)
│   │       ├── stats_cells.csv   # Cell-level statistical comparisons
│   │       ├── stats_pooled.csv  # Pooled architectural comparisons with Cliff's Delta & p-values
│   │       ├── storage.csv       # Measured data, index, and total disk storage in MiB
│   │       └── report.md         # Comprehensive markdown synthesis report
│   ├── plans/                    # Query execution plans across tiers
│   │   ├── baseline/             # baseline explain outputs & storage JSON
│   │   ├── medium/               # medium explain outputs & storage JSON
│   │   └── enterprise/           # enterprise explain outputs & storage JSON
│   ├── logs/                     # Benchmark execution logs & pytest audit log (pytest_final.log)
│   └── smoke/                    # Fast smoke test runs for verification
│
├── scripts/                      # Operational Scripts
│   ├── check_env.py              # Environment, python module, and live DB ping verification
│   └── download_data.py          # Data ingestion script for raw source data
│
└── tests/                        # 24-Test Quality & Equivalence Suite
    ├── conftest.py               # Pytest fixtures: DB connection containers, sample datasets
    ├── test_units.py             # 12 Unit tests: Zipf skew, CDF sampling, Cliff's delta, Holm, plan parser
    ├── test_equivalence.py       # 9 Equivalence tests: Cross-engine identical outputs on all queries
    └── test_harness.py           # 3 Harness tests: Open-loop Poisson scheduling, warmup, latency timers
```

---

## 3. Database Schemas & Data Tiers

### The 3 Architectural Schemas

```
1. MySQL Normalised (Relational 3NF)
   [customers] 1 ──< [orders] 1 ──< [order_items] >── 1 [products]
   • Foreign Keys, clustered PKs, secondary B-tree indexes.
   • Read requires INNER JOIN between orders, order_items, products, customers.

2. MongoDB Referenced (Normalized Document)
   [customers] ── [orders] ── [order_items] ── [products]
   • 4 separate collections.
   • Read uses $lookup aggregation pipeline or multi-round-trip lookups.

3. MongoDB Embedded (Denormalized Document)
   [customers] ── [orders { items: [ { product_id, title, unit_price, qty } ] }] ── [products]
   • Line items embedded inside orders.
   • Read order is a single O(1) primary key document lookup with ZERO joins.
```

### The 3 Dataset Tiers

All tiers are generated synthetically using reproducible random seeds (`seed=42`) with realistic Zipfian / Pareto power-law distributions (80/20 rule: 20% of customers place 80% of orders, and 20% of products generate 80% of sales):

| Tier | Orders | Order Items | Customers | Products | Data Disk Footprint |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Baseline** | 10,000 | 25,000 | 2,000 | 500 | ~15–16 MiB |
| **Medium** | 50,000 | 125,000 | 10,000 | 2,500 | ~28–34 MiB |
| **Enterprise** | 190,265 | 475,662 | 38,053 | 9,513 | ~73–95 MiB |

---

## 4. Workload Operations & Benchmark Harness

### The 7 Benchmark Operations
Every workload is a blend of 7 transactional operations executing identical logic across all 3 engines:

1. **`read_order(order_id)`** [Point Read]: Fetches order details, customer info, and all line items with product descriptions.
2. **`order_history(customer_id)`** [Range Read]: Fetches all historical orders and nested line items for a given customer sorted by timestamp descending.
3. **`top_sellers(since_date)`** [Aggregation]: Groups order items over the past 365 days, sums quantities sold, and returns the top 10 products with descriptions.
4. **`catalog_browse(category)`** [Filter Read]: Scans and pages through active product catalog items.
5. **`place_order(order_id, customer_id, items)`** [ACID Write]: Atomically inserts new order, validates stock, writes line items, and updates running customer balance.
6. **`update_stock(product_id, delta)`** [Targeted Write]: Updates inventory levels under concurrent access.
7. **`update_order_status(order_id, new_status)`** [In-Place Write]: Updates state transitions (`pending` $\rightarrow$ `shipped` $\rightarrow$ `delivered`).

### Workload Mixes
- **`read_heavy`**: 95% Reads (`read_order`, `order_history`, `top_sellers`, `catalog_browse`), 5% Writes.
- **`balanced`**: 50% Reads, 50% Writes.
- **`write_heavy`**: 10% Reads, 90% Writes (`place_order`, `update_stock`, `update_order_status`).

### Why Open-Loop Poisson Harness Matters
- **Closed-Loop (Flawed standard)**: A client sends a query, waits for the reply, and then sends the next. When the database slows down, the client naturally slows down, masking queue buildup and understating tail latency.
- **Open-Loop Poisson (Our Harness)**: Query dispatch times are scheduled based on an exponential inter-arrival distribution (Poisson process, $\lambda = 200\text{ ops/s}$). If the database lags, queries queue up, and latency measures the **complete end-to-end response time** (Queueing Delay + Service Time).
- **Measurement**: High Dynamic Range Histograms (`HdrHistogram`) track latencies from 1 microsecond to 100 seconds with 3 significant figures, recording exact $p_{50}$ (median), $p_{95}$, $p_{99}$, and $p_{99.9}$ percentiles.

---

## 5. Test Suite & Functional Equivalence (`tests/`)

Before running benchmarks, we prove that all 3 architectures are functionally and semantically identical across 24 test cases.

```
tests/
├── test_units.py          (12 Tests: No DB Needed)
├── test_equivalence.py    (9 Tests: Cross-Engine Equivalence)
└── test_harness.py        (3 Tests: Harness Timing & Queueing)
Total: 24 passed in 24.12s
```

### Detailed Test Breakdown

#### 1. `test_units.py` (Workload & Statistics Unit Tests)
- `test_mix_read_share`: Mathematically verifies that workload mixes strictly obey configured read percentages (95% for read_heavy, 50% for balanced, 10% for write_heavy).
- `test_workload_sampled_shares`: Samples 20,000 synthetic operations and verifies empirical operation frequencies match target probabilities within $\pm 1.5\%$.
- `test_workload_deterministic_and_valid`: Validates reproducible PRNG seeding, foreign key referential integrity in generated requests, and no duplicate product lines within an order.
- `test_skew_recent_orders`: Verifies temporal locality (80% of read operations target the most recent 20% of orders).
- `test_cliffs_delta_known_values`: Validates non-parametric effect size calculation ($+1.0$ for total stochastic dominance, $-1.0$, $0.0$, and verbal threshold classifications).
- `test_holm`: Verifies Holm-Bonferroni step-down correction for family-wise multiple testing control.
- `test_dunn_against_reference`: Validates post-hoc Dunn's rank-sum test against hand-calculated analytical reference values.
- `test_bootstrap_ci_contains_median`: Ensures 1,000-iteration bootstrap confidence intervals reliably cover the true empirical median.
- `test_plan_scan_detection`: Ensures the query plan parser correctly flags unindexed table scans on base tables while ignoring internal materialization and temporary tables.

#### 2. `test_equivalence.py` (Cross-Engine Semantic Equivalence)
- `test_counts_match_dataset`: Asserts MySQL, Mongo Referenced, and Mongo Embedded contain the exact same row/document count as the Parquet ground truth.
- `test_read_order_identical`: Tests orders across different IDs (`oid=1, 17, 4000, 9999`) and asserts identical nested JSON outputs across MySQL Normalised, Mongo Referenced, and Mongo Embedded.
- `test_multi_line_order_identical`: Queries complex orders with $>2$ line items to verify multi-row join and embedded array reconstruction produce identical pricing and item lists.
- `test_history_and_top_sellers_identical`: Proves that both range queries (`order_history`) and complex 365-day aggregations (`top_sellers`) yield identical result sets across all 3 engines.
- `test_same_writes_give_same_state`: Executes identical write transactions (`place_order`, `update_order`, `cancel_order`, `price_update`) across all 3 databases simultaneously, then validates that subsequent reads return identical state across all engines.

#### 3. `test_harness.py` (Harness Mechanics)
- `test_harness_short_run[normalised | referenced | embedded]`: Runs 3-second live runs against Docker containers to verify worker thread pools, Poisson arrival schedules, HdrHistogram encoding, and open-loop queueing assertions ($\text{Latency} \ge \text{Service Time}$).

---

## 6. Key Findings, Charts & Query Plans

The full benchmark grid executed **162 independent runs** across 3 designs $\times$ 3 tiers $\times$ 3 mixes $\times$ 3 concurrency levels ($c=8, 32, 128$) $\times$ 2 repetitions:

### Storage Footprint (From `storage.csv`)

| Architecture | Baseline ($10\text{k}$) | Medium ($50\text{k}$) | Enterprise ($190\text{k}$) |
| :--- | :--- | :--- | :--- |
| **MongoDB Embedded** | 16.4 MiB | 34.8 MiB | **95.6 MiB** |
| **MySQL Normalised** | 16.6 MiB | 30.7 MiB | **73.7 MiB** |
| **MongoDB Referenced**| **14.5 MiB** | **28.5 MiB** | **76.7 MiB** |

> **Key Storage Takeaway**:  
> MongoDB Embedded has the largest footprint at scale (95.6 MiB in Enterprise vs. 73.7 MiB in MySQL) due to denormalized document redundancy (repeated product titles, category strings, and embedded line items).

### Latency & Concurrency Findings (From `p50_by_clients.png` & `p99_by_clients.png`)

```
   Median Latency (p50) Under Load:
   Embedded:    [████] ~1.1 - 4.9 ms   (Fastest, zero joins)
   Normalised:  [██████] ~1.3 - 12.1 ms (Predictable B-trees)
   Referenced:  [████████████████████] ~140 - 1,262 ms (Collapses under high concurrency)
```

1. **Read-Heavy Dominance of Embedded Documents**:
   - For `read_order` and `order_history`, **MongoDB Embedded is 2–5x faster** in median latency than MySQL Normalised because all order data resides in a single BSON document on disk (a single index scan).
2. **The High-Concurrency Pitfall of MongoDB Referenced**:
   - At $c=128$ clients on balanced and write workloads, MongoDB Referenced degrades severely (p50 rises from 8.7 ms to 140 ms in baseline, and over 1,000 ms in enterprise). MongoDB's `$lookup` pipeline executes nested iteration without relational hash join optimizations, saturating CPU at 93.8%.
3. **MySQL Relational Predictability**:
   - MySQL 8.4 Normalised exhibits the most predictable tail latency ($p_{99}$) across varying concurrency levels. Its InnoDB buffer pool and optimized B-tree secondary indexes prevent catastrophic latency spikes under heavy concurrent reads.

### Query Plan Comparison (From `results/plans/enterprise/`)
- **`normalised_read_order.txt` (MySQL)**:
  Uses an `Index lookup on orders using PRIMARY (id=...)` followed by a nested loop index lookup on `order_items` using `fk_order_items_order (order_id=...)`. Cost is strictly bounded $O(\log N)$.
- **`embedded_read_order.json` (Mongo Embedded)**:
  Executes an `IXSCAN` on `{ id: 1 }` directly fetching the document in a single `FETCH` stage. Zero secondary lookups or nested stages.
- **`referenced_read_order.json` (Mongo Referenced)**:
  Requires an initial `IXSCAN` on orders followed by an `$lookup` stage with nested collection scanning and array construction, resulting in high CPU execution cycles.

---

## 7. Live Demo Cheat Sheet & Q&A

### Terminal Commands to Run During Meeting

#### A. macOS / Linux Terminal Commands
```bash
# 1. Navigate to project root & activate venv
cd db-tradeoff-benchmark
source .venv/bin/activate

# 2. Confirm database containers are healthy
docker compose -f docker/docker-compose.yml up -d --wait mysql mongo
python scripts/check_env.py

# 3. Show full test suite passing (24/24 in ~24s)
python -m pytest tests -v

# 4. Run a live 10-second sample benchmark to show real-time metrics
python -m bench.harness --design embedded --tier baseline --mix balanced --clients 8 --rate 50 --duration 10 --warmup 2 --load --out results/live_demo.json

# 5. Open analysis report and plots
cat results/full/analysis/report.md | head -n 45
open p50_by_clients.png p99_by_clients.png
```

#### B. Windows PowerShell Equivalent Commands
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
docker compose -f docker/docker-compose.yml up -d --wait mysql mongo
python scripts/check_env.py
python -m pytest tests -v
python -m bench.harness --design embedded --tier baseline --mix balanced --clients 8 --rate 50 --duration 10 --warmup 2 --load --out results/live_demo.json
Start-Process p50_by_clients.png
Start-Process p99_by_clients.png
```

---

### Supervisor Q&A Preparation

**Q1: Why did you use an open-loop Poisson arrival model instead of a standard loop like Apache JMeter or wrk?**  
> *"In a closed-loop system, clients wait for responses before sending the next query. When a database begins to saturate, closed-loop clients back off, creating a coordinated omission effect that masks tail latency. Our Poisson open-loop harness dispatches queries at strict inter-arrival intervals independently of server response, correctly capturing real-world queueing delays and realistic tail latency ($p_{99}$)."*

**Q2: Why is MongoDB configured as a single-node replica set (`rs0`) rather than standalone?**  
> *"MongoDB requires a replica set to support multi-document ACID transactions and the WiredTiger transaction oplog. In our benchmark, operations like `place_order` require transactional atomicity across collections or documents to ensure strict equivalence with MySQL's `START TRANSACTION` / `COMMIT`."*

**Q3: Doesn't denormalizing data in MongoDB Embedded cause massive storage waste?**  
> *"Yes. Our empirical measurements in `storage.csv` confirm that at enterprise scale ($190\text{k}$ orders), MongoDB Embedded consumes 95.6 MiB compared to 73.7 MiB for MySQL (a 30% storage penalty). However, it achieves a 2–5x reduction in read latency for order lookups. This clearly quantifies the fundamental architectural tradeoff: disk storage capacity vs. read query latency."*

**Q4: How do we know the three database models aren't taking shortcuts or returning different results?**  
> *"We designed `tests/test_equivalence.py`, which runs against live containers. It tests all 7 query and transaction types—including multi-line order joins, price updates, stock decrements, and 365-day aggregation rollups—and mathematically asserts that the JSON outputs returned by MySQL Normalised, Mongo Referenced, and Mongo Embedded are identical down to float precision."*

**Q5: What was the most unexpected performance finding?**  
> *"The severe performance cliff of MongoDB Referenced under concurrent load. While normalized document models seem intuitive for avoiding document growth, MongoDB's `$lookup` pipeline lacks the mature hash-join and adaptive optimization capabilities of relational engines like MySQL InnoDB. At 128 clients, Mongo Referenced experienced severe thread contention and 93% CPU saturation, whereas MySQL Normalised handled the same concurrency smoothly."*
