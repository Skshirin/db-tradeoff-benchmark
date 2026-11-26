"""Capture query plans for the read operations (RQ2: $lookup vs InnoDB JOIN).

MySQL: EXPLAIN ANALYZE; MongoDB: explain with executionStats. Plans are saved
under results/plans/<tier>/ together with a short summary that confirms the
indexes are used (no full scans of orders / order_items).

  python -m bench.plans --tier medium
"""
from __future__ import annotations

import argparse
import json
from datetime import timedelta
from pathlib import Path

from . import generator
from .designs import DESIGNS
from .designs import mongo_referenced as R
from .designs import mysql_normalised as N


def _walk(node, out):
    if isinstance(node, dict):
        st = node.get("stage")
        if st:
            out.append(st)
        for v in node.values():
            _walk(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk(v, out)
    return out


def base_table_scans(plan: str) -> list[str]:
    """'Table scan on X' lines that scan a stored table.

    A scan whose child is 'Materialize' reads a derived table (e.g. the
    10-row LIMIT subquery in order_history), not a base table, so it is
    excluded, as is 'Table scan on <temporary>' (the GROUP BY work table)."""
    lines = plan.splitlines()
    out = []
    for i, ln in enumerate(lines):
        if "Table scan on" in ln:
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if not nxt.startswith("-> Materialize") and "<temporary>" not in ln:
                out.append(ln.strip()[:160])
    return out


def main(tier: str, out: Path) -> dict:
    ds = generator.load(tier)
    out.mkdir(parents=True, exist_ok=True)
    oid = int(ds.orders.id.iloc[len(ds.orders) // 2])
    cust = int(ds.orders.customer_id.value_counts().index[0])
    since = ds.orders.created_at.max().to_pydatetime() - timedelta(days=90)
    summary = {}
    n = DESIGNS["normalised"]()
    n.load(ds)
    n_storage = n.storage_bytes()
    for name, q, args in (("read_order", N.READ_ORDER, (oid,)), ("order_history", N.HISTORY, (cust, 10)),
                          ("top_sellers", N.TOP, (since, 10))):
        plan = n.explain(q, args)
        (out / f"normalised_{name}.txt").write_text(plan)
        scans = base_table_scans(plan)
        summary[f"normalised/{name}"] = {"full_table_scan": bool(scans), "base_table_scans": scans,
                                         "derived_or_temp_table_scans": plan.count("Table scan on") - len(scans),
                                         "index_lookups": plan.count("Index lookup") + plan.count("Single-row index lookup"),
                                         "first_line": plan.splitlines()[0][:160]}
    n.close()
    r = DESIGNS["referenced"]()
    r.load(ds)
    r_storage = r.storage_bytes()
    pipes = {"read_order": ("orders", [{"$match": {"_id": oid}}, R.CUSTOMER_LOOKUP, R.ITEMS_LOOKUP]),
             "order_history": ("orders", [{"$match": {"customer_id": cust}}, {"$sort": {"created_at": -1, "_id": -1}},
                                          {"$limit": 10}, R.CUSTOMER_LOOKUP, R.ITEMS_LOOKUP]),
             "top_sellers": ("orders", [{"$match": {"created_at": {"$gte": since}, "status": {"$ne": "cancelled"}}},
                                        {"$lookup": {"from": "order_items", "localField": "_id", "foreignField": "order_id", "as": "it"}},
                                        {"$unwind": "$it"}, {"$group": {"_id": "$it.product_id", "units": {"$sum": "$it.quantity"}}},
                                        {"$sort": {"units": -1}}, {"$limit": 10}])}
    for name, (coll, p) in pipes.items():
        e = r.explain_pipeline(coll, p)
        (out / f"referenced_{name}.json").write_text(json.dumps(e, indent=1, default=str))
        stages = _walk(e, [])
        summary[f"referenced/{name}"] = {"collscan": "COLLSCAN" in stages, "ixscan": stages.count("IXSCAN"),
                                         "stages": sorted(set(stages))}
    r.close()
    em = DESIGNS["embedded"]()
    em.load(ds)
    em_storage = em.storage_bytes()
    for name, e in (("read_order", em.explain_find({"_id": oid})),
                    ("order_history", em.explain_find({"customer.id": cust}, {"created_at": -1, "_id": -1}, 10)),
                    ("top_sellers", em.explain_pipeline("orders", [
                        {"$match": {"created_at": {"$gte": since}, "status": {"$ne": "cancelled"}}}, {"$unwind": "$items"},
                        {"$group": {"_id": "$items.product_id", "units": {"$sum": "$items.quantity"}}},
                        {"$sort": {"units": -1}}, {"$limit": 10}]))):
        (out / f"embedded_{name}.json").write_text(json.dumps(e, indent=1, default=str))
        stages = _walk(e, [])
        summary[f"embedded/{name}"] = {"collscan": "COLLSCAN" in stages, "ixscan": stages.count("IXSCAN"),
                                       "stages": sorted(set(stages))}
    em.close()
    summary["storage"] = {
        "normalised": n_storage,
        "referenced": r_storage,
        "embedded": em_storage,
    }
    (out / "storage.json").write_text(json.dumps(summary["storage"], indent=1))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", default="medium")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    print(json.dumps(main(a.tier, a.out or Path("results/plans") / a.tier), indent=1))
