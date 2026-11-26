"""The three designs must answer identically - the precondition for a fair comparison."""
from datetime import datetime, timedelta

import pytest


def _approx(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return abs(float(a) - float(b)) < 0.006
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_approx(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_approx(x, y) for x, y in zip(a, b))
    return a == b


def _same(results: dict):
    names = list(results)
    for n in names[1:]:
        assert _approx(results[names[0]], results[n]), f"{names[0]} != {n}:\n{results[names[0]]}\n{results[n]}"


def test_counts_match_dataset(loaded, baseline):
    assert loaded["normalised"].max_order_id() == loaded["referenced"].max_order_id() == loaded["embedded"].max_order_id() \
        == int(baseline.orders.id.max())


@pytest.mark.parametrize("oid", [1, 17, 4000, 9999])
def test_read_order_identical(loaded, oid):
    _same({n: d.read_order(oid) for n, d in loaded.items()})


def test_multi_line_order_identical(loaded, baseline):
    multi = baseline.order_items.groupby("order_id").size()
    oid = int(multi[multi > 2].index[0])
    r = {n: d.read_order(oid) for n, d in loaded.items()}
    assert len(r["normalised"]["items"]) > 2
    _same(r)


def test_history_and_top_sellers_identical(loaded, baseline):
    cust = int(baseline.orders.customer_id.value_counts().index[0])          # most active customer
    _same({n: d.order_history(cust) for n, d in loaded.items()})
    since = baseline.orders.created_at.max().to_pydatetime() - timedelta(days=365)
    _same({n: d.top_sellers(since) for n, d in loaded.items()})


def test_same_writes_give_same_state(loaded, baseline):
    pending = baseline.orders[baseline.orders.status == "pending"]
    oid_pending = int(pending.id.iloc[0])
    prod = int(baseline.order_items[baseline.order_items.order_id == oid_pending].product_id.iloc[0])
    new_id = int(baseline.orders.id.max()) + 1
    cust = int(baseline.customers.id.iloc[3])
    when = datetime(2023, 9, 30, 12, 0, 0)
    for d in loaded.values():
        d.place_order(new_id, cust, [(prod, 2), (int(baseline.products.id.iloc[5]), 1)], when)
        d.update_order(oid_pending)
        d.cancel_order(int(baseline.orders.id.iloc[10]))
        d.price_update(prod, 12.34)
    for oid in (new_id, oid_pending, int(baseline.orders.id.iloc[10])):
        _same({n: d.read_order(oid) for n, d in loaded.items()})
    r = loaded["normalised"].read_order(new_id)
    assert r["status"] == "pending" and any(i["unit_price"] == 12.34 for i in r["items"])   # propagated to pending order
    _same({n: d.top_sellers(datetime(2023, 1, 1)) for n, d in loaded.items()})
