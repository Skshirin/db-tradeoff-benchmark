"""Stream Amazon Reviews'23 raw JSONL into the six-entity e-commerce model.

* Keeps only verified purchases of products that have a valid price.
* Never stores review text or review titles (ethics section of the proposal):
  only user_id (hashed), parent_asin and timestamp are read from reviews.
* A user's verified purchases on the same UTC day form one order (real basket
  sizes); repeated purchases of a product in that order become its quantity.
* Sellers come from the product's `store` field, categories from the most
  specific listed category (else the main category).

Output (data/processed/*.parquet): categories, sellers, products, customers,
orders, order_items.

  python -m bench.preprocess --raw data/raw/raw --out data/processed
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _price(v) -> float | None:
    if v is None:
        return None
    try:
        p = float(str(v).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None
    return round(p, 2) if 0 < p < 10000 else None


def load_products(meta_files: list[Path]) -> dict[str, dict]:
    products = {}
    for f in meta_files:
        cat_file = f.stem.replace("meta_", "").replace("_", " ")
        with open(f) as fh:
            for line in fh:
                d = json.loads(line)
                p = _price(d.get("price"))
                if p is None:
                    continue
                cats = [c for c in (d.get("categories") or []) if c]
                category = cats[1] if len(cats) > 1 else (cats[0] if cats else (d.get("main_category") or cat_file))
                products[d["parent_asin"]] = {
                    "asin": d["parent_asin"], "title": (d.get("title") or "")[:200], "price": p,
                    "store": (d.get("store") or "Unknown seller")[:120], "category": category[:120],
                    "main_category": d.get("main_category") or cat_file}
    return products


def stream_purchases(review_files: list[Path], products: dict) -> dict:
    """(user_hash, day) -> Counter(asin) ; plus first timestamp per order."""
    baskets: dict[tuple, Counter] = defaultdict(Counter)
    first_ts: dict[tuple, int] = {}
    stats = Counter()
    for f in review_files:
        with open(f) as fh:
            for line in fh:
                d = json.loads(line)          # text/title are parsed but never kept
                stats["reviews"] += 1
                if not d.get("verified_purchase"):
                    continue
                stats["verified"] += 1
                asin = d.get("parent_asin")
                if asin not in products:
                    continue
                stats["verified_priced"] += 1
                user = hashlib.sha256(d["user_id"].encode()).hexdigest()[:16]
                ts = int(d["timestamp"])
                day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).date().isoformat()
                key = (user, day)
                baskets[key][asin] += 1
                first_ts[key] = min(first_ts.get(key, ts), ts)
    return {"baskets": baskets, "first_ts": first_ts, "stats": dict(stats)}


def build(raw: Path, out: Path) -> dict:
    metas = sorted(raw.glob("meta_categories/meta_*.jsonl"))
    reviews = sorted(raw.glob("review_categories/*.jsonl"))
    products = load_products(metas)
    s = stream_purchases(reviews, products)
    baskets, first_ts = s["baskets"], s["first_ts"]
    used = sorted({a for b in baskets.values() for a in b})
    cats = sorted({products[a]["category"] for a in used})
    sellers = sorted({products[a]["store"] for a in used})
    cat_id = {c: i + 1 for i, c in enumerate(cats)}
    sel_id = {c: i + 1 for i, c in enumerate(sellers)}
    prod_id = {a: i + 1 for i, a in enumerate(used)}
    users = sorted({u for u, _ in baskets})
    cust_id = {u: i + 1 for i, u in enumerate(users)}
    keys = sorted(baskets, key=lambda k: (first_ts[k], k))
    orders, items = [], []
    for oid, k in enumerate(keys, start=1):
        orders.append({"id": oid, "customer_id": cust_id[k[0]], "created_at": first_ts[k]})
        for line, (asin, q) in enumerate(sorted(baskets[k].items()), start=1):
            items.append({"order_id": oid, "line_no": line, "product_id": prod_id[asin], "quantity": q,
                          "unit_price": products[asin]["price"]})
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"id": i, "name": c} for c, i in cat_id.items()]).to_parquet(out / "categories.parquet")
    pd.DataFrame([{"id": i, "name": c} for c, i in sel_id.items()]).to_parquet(out / "sellers.parquet")
    pd.DataFrame([{"id": prod_id[a], "asin": a, "title": products[a]["title"], "price": products[a]["price"],
                   "category_id": cat_id[products[a]["category"]], "seller_id": sel_id[products[a]["store"]]}
                  for a in used]).to_parquet(out / "products.parquet")
    pd.DataFrame([{"id": i, "user_hash": u} for u, i in cust_id.items()]).to_parquet(out / "customers.parquet")
    pd.DataFrame(orders).to_parquet(out / "orders.parquet")
    pd.DataFrame(items).to_parquet(out / "order_items.parquet")
    summary = {**s["stats"], "products_with_price_in_meta": len(products), "products_used": len(used),
               "categories": len(cats), "sellers": len(sellers), "customers": len(users), "orders": len(orders),
               "order_items": len(items), "meta_files": [m.name for m in metas], "review_files": [r.name for r in reviews]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=Path("data/raw/raw"))
    ap.add_argument("--out", type=Path, default=Path("data/processed"))
    a = ap.parse_args()
    print(json.dumps(build(a.raw, a.out), indent=1))
