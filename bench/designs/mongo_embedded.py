"""Case 3 - embedded (MongoDB 8): each order document embeds a customer
snapshot and product snapshots (title, category, seller, unit price) of its
lines. Reads are single point reads; order writes touch one document.
The catalogue (products with category/seller names, customers, categories,
sellers) remains in its own collections as the source of truth.

Price updates must propagate to the snapshots in pending orders
(update_many with an aggregation-pipeline update); this is not wrapped in a
transaction, so it is not atomic with the catalogue update - a deliberate
property of the embedded design, documented in docs/SPEC.md."""
from __future__ import annotations

from datetime import datetime

# pyrefly: ignore[missing-import]
from pymongo import ASCENDING, DESCENDING, IndexModel

from . import _mongo_common as M

DB = "shop_emb"


def _shape(d: dict) -> dict:
    return {"order_id": d["_id"], "customer_id": d["customer"]["id"], "customer_name": d["customer"]["name"],
            "status": d["status"], "created_at": M.norm_dt(d["created_at"]), "total": round(d["total"], 2),
            "items": [{k: i[k] for k in ("line_no", "product_id", "title", "category", "seller", "unit_price", "quantity")}
                      for i in d["items"]]}


def _total_expr():
    return {"$round": [{"$sum": {"$map": {"input": "$items", "in": {"$multiply": ["$$this.unit_price", "$$this.quantity"]}}}}, 2]}


class MongoEmbedded:
    name = "embedded"
    engine = "mongo"

    def __init__(self):
        self.cl = M.client()
        self.db = self.cl.get_database(DB, write_concern=M.wc())

    def close(self):
        pass

    def setup(self) -> None:
        self.cl.drop_database(DB)
        self.db.orders.create_indexes([IndexModel([("customer.id", ASCENDING), ("created_at", ASCENDING)]),
                                       IndexModel([("created_at", ASCENDING)]), IndexModel([("status", ASCENDING)]),
                                       IndexModel([("items.product_id", ASCENDING)])])
        self.db.products.create_indexes([IndexModel([("category_id", ASCENDING)]), IndexModel([("seller_id", ASCENDING)])])

    def load(self, ds, batch: int = 5000) -> None:
        self.setup()
        cats = dict(ds.categories[["id", "name"]].itertuples(index=False))
        sels = dict(ds.sellers[["id", "name"]].itertuples(index=False))
        prods = {int(i): {"_id": int(i), "asin": a, "title": t, "price": float(p), "stock": int(s), "category_id": int(cg),
                          "seller_id": int(sl), "category": cats[cg], "seller": sels[sl]}
                 for i, a, t, p, s, cg, sl in ds.products[["id", "asin", "title", "price", "stock", "category_id",
                                                           "seller_id"]].itertuples(index=False)}
        custs = {int(i): {"id": int(i), "name": n, "email": e, "city": c}
                 for i, n, e, c in ds.customers[["id", "name", "email", "city"]].itertuples(index=False)}

        def ins(coll, docs):
            for i in range(0, len(docs), batch):
                self.db[coll].insert_many(docs[i:i + batch], ordered=False)
        ins("categories", [{"_id": int(i), "name": n} for i, n in cats.items()])
        ins("sellers", [{"_id": int(i), "name": n} for i, n in sels.items()])
        ins("customers", [{"_id": k, **{x: v[x] for x in ("name", "email", "city")}} for k, v in custs.items()])
        ins("products", list(prods.values()))
        lines: dict[int, list] = {}
        for o, l, p, q, u in ds.order_items[["order_id", "line_no", "product_id", "quantity", "unit_price"]].itertuples(index=False):
            pr = prods[int(p)]
            lines.setdefault(int(o), []).append({"line_no": int(l), "product_id": int(p), "title": pr["title"],
                                                 "category": pr["category"], "seller": pr["seller"],
                                                 "unit_price": float(u), "quantity": int(q)})
        ins("orders", [{"_id": int(i), "customer": custs[int(c)], "status": st, "created_at": ca.to_pydatetime(),
                        "total": float(t), "items": lines[int(i)]}
                       for i, c, st, ca, t in ds.orders[["id", "customer_id", "status", "created_at", "total"]].itertuples(index=False)])

    # ------------------------------------------------------------- operations
    def place_order(self, order_id: int, customer_id: int, lines: list[tuple[int, int]], created_at: datetime) -> None:
        prods = {p["_id"]: p for p in self.db.products.find({"_id": {"$in": [p for p, _ in lines]}},
                                                            {"title": 1, "price": 1, "category": 1, "seller": 1})}
        c = self.db.customers.find_one({"_id": customer_id})
        items = [{"line_no": i + 1, "product_id": p, "title": prods[p]["title"], "category": prods[p]["category"],
                  "seller": prods[p]["seller"], "unit_price": prods[p]["price"], "quantity": q} for i, (p, q) in enumerate(lines)]
        self.db.orders.insert_one({"_id": order_id, "customer": {"id": c["_id"], "name": c["name"], "email": c["email"],
                                                                 "city": c["city"]},
                                   "status": "pending", "created_at": created_at,
                                   "total": round(sum(i["unit_price"] * i["quantity"] for i in items), 2), "items": items})

    def read_order(self, order_id: int) -> dict | None:
        d = self.db.orders.find_one({"_id": order_id})
        return _shape(d) if d else None

    def update_order(self, order_id: int) -> None:
        self.db.orders.update_one({"_id": order_id}, [
            {"$set": {"items": {"$map": {"input": "$items", "in": {"$cond": [
                {"$eq": ["$$this.line_no", 1]}, {"$mergeObjects": ["$$this", {"quantity": {"$add": ["$$this.quantity", 1]}}]},
                "$$this"]}}}}},
            {"$set": {"total": _total_expr()}}])

    def cancel_order(self, order_id: int) -> None:
        self.db.orders.update_one({"_id": order_id, "status": {"$ne": "cancelled"}}, {"$set": {"status": "cancelled"}})

    def order_history(self, customer_id: int, n: int = 10) -> list[dict]:
        return [_shape(d) for d in self.db.orders.find({"customer.id": customer_id}).sort([("created_at", -1), ("_id", -1)]).limit(n)]

    def price_update(self, product_id: int, new_price: float) -> None:
        self.db.products.update_one({"_id": product_id}, {"$set": {"price": new_price}})
        self.db.orders.update_many({"status": "pending", "items.product_id": product_id}, [
            {"$set": {"items": {"$map": {"input": "$items", "in": {"$cond": [
                {"$eq": ["$$this.product_id", product_id]}, {"$mergeObjects": ["$$this", {"unit_price": new_price}]},
                "$$this"]}}}}},
            {"$set": {"total": _total_expr()}}])

    def top_sellers(self, since: datetime, n: int = 10) -> list[tuple]:
        r = self.db.orders.aggregate([
            {"$match": {"created_at": {"$gte": since}, "status": {"$ne": "cancelled"}}},
            {"$unwind": "$items"},
            {"$group": {"_id": "$items.product_id", "units": {"$sum": "$items.quantity"}, "title": {"$first": "$items.title"}}},
            {"$sort": {"units": -1, "_id": 1}}, {"$limit": n}])
        return [(d["_id"], d["title"], int(d["units"])) for d in r]

    # ------------------------------------------------------------- measurement
    def explain_pipeline(self, coll: str, pipeline: list) -> dict:
        return self.db.command("explain", {"aggregate": coll, "pipeline": pipeline, "cursor": {}}, verbosity="executionStats")

    def explain_find(self, filt: dict, sort=None, limit: int = 0) -> dict:
        cmd = {"find": "orders", "filter": filt}
        if sort:
            cmd["sort"] = sort
        if limit:
            cmd["limit"] = limit
        return self.db.command("explain", cmd, verbosity="executionStats")

    def storage_bytes(self) -> dict:
        return M.storage_bytes(self.db)

    def io_counters(self) -> dict:
        return M.io_counters(self.db)

    def max_order_id(self) -> int:
        d = self.db.orders.find_one(sort=[("_id", DESCENDING)], projection={"_id": 1})
        return int(d["_id"]) if d else 0
