"""Seeded data generator: builds the baseline / medium / enterprise tiers from the
processed Amazon Reviews'23 data.

* Tiers are defined by number of orders. Whole customers are drawn in a seeded
  random order until the target is reached, so each tier keeps the real basket
  sizes and the product-popularity skew of the source data.
* The product catalogue (prices, categories, sellers) is the same in every tier.
* Synthetic attributes (no real personal data): customer name / e-mail
  (example.test) / city from Faker with a fixed seed; product stock; order
  status by recency (newest 5% pending, next 10% shipped, rest delivered).

  python -m bench.generator --tier baseline   -> data/tiers/baseline/*.parquet
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

PROCESSED = Path("data/processed")
TIERS_DIR = Path("data/tiers")
TIERS = {"baseline": 10_000, "medium": 50_000, "enterprise": 200_000}
SEED = 2026


@dataclass
class Dataset:
    tier: str
    categories: pd.DataFrame
    sellers: pd.DataFrame
    products: pd.DataFrame
    customers: pd.DataFrame
    orders: pd.DataFrame
    order_items: pd.DataFrame

    def counts(self) -> dict:
        return {k: len(getattr(self, k)) for k in ("categories", "sellers", "products", "customers", "orders", "order_items")}


def build_tier(tier: str, processed: Path = PROCESSED, seed: int = SEED) -> Dataset:
    rng = np.random.default_rng(seed)
    cats = pd.read_parquet(processed / "categories.parquet")
    sellers = pd.read_parquet(processed / "sellers.parquet")
    products = pd.read_parquet(processed / "products.parquet")
    orders = pd.read_parquet(processed / "orders.parquet")
    items = pd.read_parquet(processed / "order_items.parquet")
    target = min(TIERS[tier], len(orders))
    per_cust = orders.groupby("customer_id").size()
    order_of_customers = rng.permutation(per_cust.index.to_numpy())
    cum = per_cust.loc[order_of_customers].cumsum().to_numpy()
    chosen = set(order_of_customers[: int(np.searchsorted(cum, target)) + 1])
    o = orders[orders.customer_id.isin(chosen)].sort_values(["created_at", "id"]).reset_index(drop=True)
    # renumber orders 1..n by time; customers 1..m
    o["old_id"] = o["id"]
    o["id"] = np.arange(1, len(o) + 1)
    cmap = {c: i + 1 for i, c in enumerate(sorted(chosen))}
    o["customer_id"] = o["customer_id"].map(cmap)
    n = len(o)
    status = np.full(n, "delivered", dtype=object)
    status[int(n * 0.85):] = "shipped"
    status[int(n * 0.95):] = "pending"
    o["status"] = status
    o["created_at"] = pd.to_datetime(o["created_at"], unit="ms")
    it = items.merge(o[["old_id", "id"]], left_on="order_id", right_on="old_id")
    it = it.drop(columns=["order_id", "old_id"]).rename(columns={"id": "order_id"})[
        ["order_id", "line_no", "product_id", "quantity", "unit_price"]].sort_values(["order_id", "line_no"]).reset_index(drop=True)
    totals = (it.quantity * it.unit_price).groupby(it.order_id).sum().round(2)
    o["total"] = o["id"].map(totals)
    o = o.drop(columns=["old_id"])
    fake = Faker("en_GB")
    fake.seed_instance(seed)
    cust = pd.DataFrame({"id": list(cmap.values())})
    cust["name"] = [fake.name() for _ in range(len(cust))]
    cust["email"] = [f"customer{i:07d}@example.test" for i in cust["id"]]
    cust["city"] = [fake.city() for _ in range(len(cust))]
    prods = products.copy()
    prods["stock"] = rng.integers(20, 500, len(prods))
    return Dataset(tier, cats, sellers, prods, cust, o, it)


def save(ds: Dataset, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for k in ("categories", "sellers", "products", "customers", "orders", "order_items"):
        getattr(ds, k).to_parquet(out / f"{k}.parquet")
    basket = ds.order_items.groupby("order_id").size()
    pop = ds.order_items.groupby("product_id").quantity.sum().sort_values(ascending=False)
    top1 = pop.head(max(1, len(pop) // 100)).sum() / pop.sum()
    (out / "manifest.json").write_text(json.dumps({
        "tier": ds.tier, "seed": SEED, **ds.counts(),
        "basket_size_mean": round(float(basket.mean()), 3), "basket_size_max": int(basket.max()),
        "share_of_units_from_top1pct_products": round(float(top1), 3),
        "date_range": [str(ds.orders.created_at.min()), str(ds.orders.created_at.max())]}, indent=1))


def load(tier: str, base: Path = TIERS_DIR) -> Dataset:
    d = base / tier
    return Dataset(tier, *(pd.read_parquet(d / f"{k}.parquet") for k in
                           ("categories", "sellers", "products", "customers", "orders", "order_items")))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", nargs="+", default=list(TIERS))
    a = ap.parse_args()
    for t in a.tier:
        ds = build_tier(t)
        save(ds, TIERS_DIR / t)
        print(t, (TIERS_DIR / t / "manifest.json").read_text())
