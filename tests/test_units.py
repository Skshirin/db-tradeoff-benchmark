"""Unit tests that need no database: workload mixes, statistics, plan parsing."""
from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from scipy import stats

from bench import analyse, generator
from bench.plans import base_table_scans
from bench.workload import MIXES, READS, Workload


@pytest.fixture(scope="module")
def ds():
    return generator.load("baseline")


@pytest.mark.parametrize("mix,read_share", [("read_heavy", 0.95), ("balanced", 0.50), ("write_heavy", 0.10)])
def test_mix_read_share(mix, read_share):
    assert sum(MIXES[mix].values()) == pytest.approx(1.0)
    assert sum(v for k, v in MIXES[mix].items() if k in READS) == pytest.approx(read_share)


@pytest.mark.parametrize("mix", list(MIXES))
def test_workload_sampled_shares(ds, mix):
    wl = Workload(ds, mix, seed=3, first_new_order_id=10**7)
    c = Counter(wl.next().name for _ in range(20000))
    reads = sum(v for k, v in c.items() if k in READS) / 20000
    assert reads == pytest.approx(sum(v for k, v in MIXES[mix].items() if k in READS), abs=0.015)


def test_workload_deterministic_and_valid(ds):
    a = [Workload(ds, "balanced", 5, 10**7).next() for _ in range(1)]
    w1, w2 = Workload(ds, "balanced", 5, 10**7), Workload(ds, "balanced", 5, 10**7)
    s1, s2 = [w1.next() for _ in range(500)], [w2.next() for _ in range(500)]
    assert [(o.name, repr(o.args)) for o in s1] == [(o.name, repr(o.args)) for o in s2]
    assert a
    prods, custs = set(ds.products.id), set(ds.customers.id)
    new_ids = []
    for o in s1:
        if o.name == "place_order":
            oid, cust, lines, _ = o.args
            new_ids.append(oid)
            assert cust in custs and lines and all(p in prods and q >= 1 for p, q in lines)
            assert len({p for p, _ in lines}) == len(lines)          # no duplicate product lines
        elif o.name in ("read_order", "update_order", "cancel_order"):
            assert 1 <= o.args[0] <= ds.orders.id.max()
        elif o.name == "price_update":
            assert o.args[0] in prods and o.args[1] > 0
    assert len(new_ids) == len(set(new_ids)) and min(new_ids) >= 10**7


def test_skew_recent_orders(ds):
    wl = Workload(ds, "read_heavy", 9, 10**7)
    ids = np.array([wl._order() for _ in range(20000)])
    share_recent = (ids >= wl.recent_from).mean()
    assert share_recent == pytest.approx(0.8 + 0.2 * 0.2, abs=0.02)


def test_cliffs_delta_known_values():
    assert analyse.cliffs_delta([3, 4, 5], [0, 1, 2]) == 1.0
    assert analyse.cliffs_delta([0, 1, 2], [3, 4, 5]) == -1.0
    assert analyse.cliffs_delta([1, 2], [1, 2]) == 0.0
    # 1 vs (1,2): one tie, one less -> (0-1)/2
    assert analyse.cliffs_delta([1], [1, 2]) == -0.5
    assert analyse.cliffs_label(0.1) == "negligible" and analyse.cliffs_label(-0.5) == "large"


def test_holm():
    assert analyse.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_dunn_against_reference():
    # Reference values computed by hand from the Dunn formula on this data (no ties):
    g = {"a": [1, 2, 3], "b": [4, 5, 6], "c": [7, 8, 9]}
    rows = {(r["a"], r["b"]): r for r in analyse.dunn(g)}
    n = 9
    se = np.sqrt(n * (n + 1) / 12 * (1 / 3 + 1 / 3))
    assert rows[("a", "c")]["z"] == pytest.approx((2 - 8) / se)
    assert rows[("a", "b")]["p"] == pytest.approx(2 * stats.norm.sf(3 / se))
    assert rows[("a", "c")]["p_holm"] == pytest.approx(min(1, 3 * rows[("a", "c")]["p"]))


def test_bootstrap_ci_contains_median():
    x = np.random.default_rng(1).normal(10, 1, 50)
    lo, hi = analyse.boot_ci_median(x)
    assert lo < np.median(x) < hi and hi - lo < 1.5


def test_plan_scan_detection():
    derived = ("-> Table scan on o  (cost=8.96..11.3 rows=10)\n"
               "    -> Materialize  (cost=8.7..8.7 rows=10)\n")
    temp = "-> Table scan on <temporary>  (actual time=1.8..1.9 rows=194 loops=1)\n    -> Aggregate\n"
    base = "-> Table scan on orders  (cost=5000 rows=50000)\n"
    assert base_table_scans(derived) == [] and base_table_scans(temp) == []
    assert base_table_scans(base) == ["-> Table scan on orders  (cost=5000 rows=50000)"]
