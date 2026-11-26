# Benchmark specification (as implemented)

This file fixes the configuration used by the prototype. Where it differs from
the proposal or the Week 2 report, the difference is stated.

## 1. Logical model and data

Six entities: **customer, seller, category, product, order, order item**.

Source: Amazon Reviews'23 (McAuley Lab, Hugging Face `McAuley-Lab/Amazon-Reviews-2023`),
raw review and item-metadata JSONL for five categories: All_Beauty,
Health_and_Personal_Care, Digital_Music, Magazine_Subscriptions, Gift_Cards
(`scripts/download_data.py`, about 1.1 GB).

Preprocessing (`bench/preprocess.py`):

* keep verified purchases of products that have a price in the metadata (0 < price < 10,000);
* review text and review title are **never read into the output**; user IDs are replaced by a
  SHA-256 hash (16 hex characters);
* an **order** = all verified purchases by one user on one UTC day; quantity = number of times the
  product appears in that group; unit price = metadata price;
* category = second element of `categories` (first if only one, else `main_category`);
  seller = `store`.

| | count |
|---|---|
| reviews read | 1,549,990 |
| verified | 1,376,341 |
| verified and priced | 471,779 |
| products used | 58,007 |
| categories / sellers | 20 / 31,129 |
| customers / orders / order items | 433,546 / 455,907 / 465,934 |

Scale tiers (`bench/generator.py`, seed 2026): whole customers are drawn in seeded random order until the
order target is reached; orders are renumbered 1..n by time. Customer names, e-mail (`@example.test`)
and city are synthetic (Faker en_GB, seeded). Order status: newest 5 % pending, next 10 % shipped, rest
delivered. Stock: random 20-500.

| tier | orders | notes |
|---|---|---|
| baseline | 10,000 | used for tests and the pilot grid |
| medium | 50,000 | 47,520 customers, 51,092 items, top-1 % products = 31 % of units |
| enterprise | 200,000 | generated (190,265 customers, 204,471 items); **not yet benchmarked** |

All tiers include the full catalogue (58,007 products). The real basket size is small
(mean 1.02 items per order, max 21) - see STATUS.md for what this means for RQ1.

**Difference from the Week 2 report:** the report listed *address* as the sixth entity
(synthetic). The implementation uses *seller* (from the real `store` field) instead,
because it is real data and gives `read_order` a fourth join; the customer's city is kept
as a customer attribute.

## 2. Physical designs

| | MySQL normalised (`shop`) | MongoDB referenced (`shop_ref`) | MongoDB embedded (`shop_emb`) |
|---|---|---|---|
| layout | 6 tables, 3NF, foreign keys | 6 collections, IDs as references | `orders` embeds a customer snapshot and item snapshots (title, category, seller, unit price); `products` carries category and seller names |
| reads | JOINs | `$lookup` (nested) | single document |
| writes | ACID transactions | multi-document transactions (`with_transaction`) | single-document updates |

### Index parity

| access path | MySQL | referenced | embedded |
|---|---|---|---|
| order by id | PK `orders.id` | `_id` | `_id` |
| history | `(customer_id, created_at)` | `(customer_id, created_at)` | `(customer.id, created_at)` |
| top sellers date filter | `(created_at)` | `(created_at)` | `(created_at)` |
| status | `(status)` | `(status)` | `(status)` |
| lines of an order | PK `(order_id, line_no)` | unique `(order_id, line_no)` | embedded array |
| orders containing a product | `order_items(product_id)` | `order_items(product_id)` | multikey `(items.product_id)` |
| product -> category / seller | `(category_id)`, `(seller_id)` + FKs | `(category_id)`, `(seller_id)` | `(category_id)`, `(seller_id)` |

Query plans for the three read operations are saved in `results/plans/medium/`
(`python -m bench.plans --tier medium`): no full scan of a stored table / no `COLLSCAN` in any design.
The only `Table scan` lines in MySQL are on the 10-row derived table of the history sub-query and on the
GROUP BY temporary table.

## 3. Operations (identical semantics in all designs)

| operation | semantics | MySQL | referenced | embedded |
|---|---|---|---|---|
| place_order | insert order + lines at current prices, total = sum | txn: 1 + k inserts | txn: 1 + k inserts | 1 insert |
| read_order | order + customer + lines with product title, category, seller | 6-way JOIN | `$lookup` x4 | find by `_id` |
| update_order | +1 quantity on line 1, recompute total | txn | txn | 1 pipeline update |
| cancel_order | status = cancelled | 1 update | 1 update | 1 update |
| order_history | customer's 10 newest orders with lines | LIMIT sub-query + JOINs | `$sort/$limit` + `$lookup` | find + sort + limit |
| price_update | catalogue price + re-price lines of *pending* orders containing the product, recompute their totals | txn | txn | 2 updates, **not atomic** (see below) |
| top_sellers | top 10 products by units since (latest date - 90 days), excluding cancelled | GROUP BY | `$lookup` + `$group` | `$unwind` + `$group` |

`tests/test_equivalence.py` loads the baseline tier into all three designs and checks that the
counts, `read_order`, `order_history`, `top_sellers` and the state after the same write sequence are
identical.

**Embedded price propagation is not atomic by design**: the catalogue update and the update of
the pending orders' snapshots are two separate single-statement writes (the second is an
`update_many`, atomic per document only). This is the realistic embedded pattern and is part of the
trade-off being measured; a reader can briefly see a new catalogue price with old order lines.

## 4. Environment

* Docker Engine 29.9.2, Compose v5.6.1; images `mysql:8.4` (8.4.13) and `mongo:8.0` (8.0.34).
* Each container: `cpus: 1.0`, `mem_limit: 2g` (shared YAML anchor). Cache: InnoDB buffer pool
  512 MB = WiredTiger cache 0.5 GB.
* MongoDB runs as a single-node replica set `rs0` (needed for transactions).
* Only one container runs during measurement (`bench/run_grid.py` stops the other); only the design
  under test is loaded.
* Optional Prometheus v2.53 + cAdvisor v0.49.1 (compose profile `monitoring`) - **not used for the
  recorded numbers**; container CPU/memory come from `docker stats` sampled during the window.

### Durability alignment

| MySQL | MongoDB |
|---|---|
| `innodb_flush_log_at_trx_commit=1` (redo log fsync at every commit) | write concern `j: true` (journal flushed before ack) |
| `sync_binlog=1` (binlog fsync at every commit) | `w: "majority"` (on one node = that node) |
| `innodb_flush_method=O_DIRECT` | WiredTiger default |

On a **single-node** replica set `w:"majority"` adds no replication guarantee, so the effective
guarantee on both sides is "acknowledged only after the commit record is fsynced on the one
server". This answers the Week 2 supervisor question as **equivalent for crash durability on one
node**, with two caveats to state in the dissertation: (1) MySQL fsyncs two logs (redo + binlog,
group-committed) while MongoDB fsyncs one journal, so MySQL pays a little more per commit for the same
guarantee; (2) neither configuration protects against loss of the single disk/host.

## 5. Workload and measurement

* Mixes (`bench/workload.py`): read_heavy 95 % reads, balanced 50 %, write_heavy 10 %
  (per-operation shares in the file).
* Skew from the real data: customers weighted by their number of orders; products weighted by units
  sold; basket sizes drawn from the real distribution; read/update/cancel target the newest 20 % of
  orders with probability 0.8.
* **Open loop**: Poisson arrivals at a fixed target rate are generated in advance; a dispatcher
  releases each operation at its intended time to a pool of `clients` worker threads (one connection
  each for MySQL; one pooled `MongoClient`, max 300). Latency = completion - *intended* start, so
  queueing is included (no coordinated omission). Service time is recorded separately.
* HdrHistogram 1 µs - 120 s, 3 significant digits, per operation and for all / reads / writes;
  encoded histograms are stored in every result file.
* Warm-up (not recorded) then the measurement window. Throughput = operations completed in the window
  / window length. Errors are counted per operation and never dropped silently.
* Write amplification = bytes written by the engine during the window / write operations completed:
  MySQL `Innodb_data_written + Binlog_bytes_written`; MongoDB WiredTiger block-manager
  `bytes written + log bytes written`.
* Storage = `data_length + index_length` (MySQL, after `ANALYZE TABLE`, stats cache disabled) and
  `storageSize + indexSize` (MongoDB, after `fsync`).
* Energy: Intel RAPL is read if `/sys/class/powercap/intel-rapl:*` exists; otherwise every result
  records `energy_j = null` with a note. Nothing is estimated.

## 6. Statistics (`bench/analyse.py`)

Kruskal-Wallis across the three designs, Dunn post-hoc (tie-corrected, Holm-adjusted),
Cliff's delta for each pair, and percentile bootstrap 95 % CI (5,000 resamples) of each design's
median. Applied per (tier, mix, clients) cell and pooled over client counts per (tier, mix).
