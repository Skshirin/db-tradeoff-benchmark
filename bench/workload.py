"""YCSB-style operation mixes and skewed key choice from the real data.

Mixes (share of all operations):
  read_heavy   95% reads / 5% writes
  balanced     50% / 50%
  write_heavy  10% / 90%

Access skew taken from the dataset itself:
  * customers for order history / new orders: weighted by their number of orders
  * products in new orders and price updates: weighted by units sold (real popularity)
  * basket sizes of new orders: drawn from the real basket-size distribution
  * orders to read / update / cancel: 80% from the newest 20% of orders, 20% uniform
"""
from __future__ import annotations

import itertools
import threading
from dataclasses import dataclass
from datetime import timedelta

import numpy as np

MIXES = {
    "read_heavy": {"read_order": 0.60, "order_history": 0.34, "top_sellers": 0.01,
                   "place_order": 0.03, "update_order": 0.01, "cancel_order": 0.005, "price_update": 0.005},
    "balanced": {"read_order": 0.30, "order_history": 0.19, "top_sellers": 0.01,
                 "place_order": 0.30, "update_order": 0.10, "cancel_order": 0.05, "price_update": 0.05},
    "write_heavy": {"read_order": 0.06, "order_history": 0.035, "top_sellers": 0.005,
                    "place_order": 0.55, "update_order": 0.15, "cancel_order": 0.10, "price_update": 0.10},
}
READS = {"read_order", "order_history", "top_sellers"}


@dataclass
class Op:
    name: str
    args: tuple


class Workload:
    def __init__(self, ds, mix: str, seed: int, first_new_order_id: int):
        self.rng = np.random.default_rng(seed)
        m = MIXES[mix]
        self.ops, self.p = list(m), np.array(list(m.values())) / sum(m.values())
        oc = ds.orders.customer_id.value_counts()
        self.cust, self.cust_p = oc.index.to_numpy(), (oc / oc.sum()).to_numpy()
        self.cust_cdf = np.cumsum(self.cust_p)
        self.cust_cdf[-1] = 1.0
        pop = ds.order_items.groupby("product_id").quantity.sum()
        self.prod, self.prod_p = pop.index.to_numpy(), (pop / pop.sum()).to_numpy()
        self.prod_cdf = np.cumsum(self.prod_p)
        self.prod_cdf[-1] = 1.0
        self.price = ds.products.set_index("id").price.to_dict()
        bs = ds.order_items.groupby("order_id").size().value_counts()
        self.bsize, self.bsize_p = bs.index.to_numpy(), (bs / bs.sum()).to_numpy()
        self.bsize_cdf = np.cumsum(self.bsize_p)
        self.bsize_cdf[-1] = 1.0
        self.n_orders = int(ds.orders.id.max())
        self.recent_from = int(self.n_orders * 0.8)
        self.since = ds.orders.created_at.max().to_pydatetime() - timedelta(days=90)
        self.now = ds.orders.created_at.max().to_pydatetime()
        self._ids = itertools.count(first_new_order_id)
        self._lock = threading.Lock()

    def _order(self) -> int:
        if self.rng.random() < 0.8:
            return int(self.rng.integers(self.recent_from, self.n_orders + 1))
        return int(self.rng.integers(1, self.n_orders + 1))

    def _choice_cust(self) -> int:
        return int(self.cust[min(np.searchsorted(self.cust_cdf, self.rng.random()), len(self.cust) - 1)])

    def _choice_prod(self) -> int:
        return int(self.prod[min(np.searchsorted(self.prod_cdf, self.rng.random()), len(self.prod) - 1)])

    def _choice_bsize(self) -> int:
        return int(self.bsize[min(np.searchsorted(self.bsize_cdf, self.rng.random()), len(self.bsize) - 1)])

    def next(self) -> Op:
        name = self.ops[self.rng.choice(len(self.ops), p=self.p)]
        if name == "read_order":
            return Op(name, (self._order(),))
        if name == "order_history":
            return Op(name, (self._choice_cust(),))
        if name == "top_sellers":
            return Op(name, (self.since,))
        if name == "place_order":
            k = self._choice_bsize()
            idxs = np.searchsorted(self.prod_cdf, self.rng.random(k))
            prods = list(dict.fromkeys(int(self.prod[min(idx, len(self.prod) - 1)]) for idx in idxs))
            lines = [(p, int(self.rng.integers(1, 3))) for p in prods]
            with self._lock:
                oid = next(self._ids)
            self.now += timedelta(seconds=1)
            return Op(name, (oid, self._choice_cust(), lines, self.now))
        if name in ("update_order", "cancel_order"):
            return Op(name, (self._order(),))
        if name == "price_update":
            p = self._choice_prod()
            return Op(name, (p, round(float(self.price[p]) * float(self.rng.uniform(0.9, 1.1)), 2)))
        raise ValueError(name)
