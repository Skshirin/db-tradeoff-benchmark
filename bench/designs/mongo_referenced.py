"""Case 2 - referenced (MongoDB 8): six collections linked by ID references.
Reads re-assemble orders with $lookup; multi-collection writes use
multi-document transactions (single-node replica set)."""
from __future__ import annotations

from datetime import datetime

# pyrefly: ignore[missing-import]
from pymongo import ASCENDING, DESCENDING, IndexModel

from . import _mongo_common as M

DB = "shop_ref"

PRODUCT_LOOKUP = {"$lookup": {"from": "products", "localField": "product_id", "foreignField": "_id", "as": "p", "pipeline": [
    {"$lookup": {"from": "categories", "localField": "category_id", "foreignField": "_id", "as": "cat"}},
    {"$lookup": {"from": "sellers", "localField": "seller_id", "foreignField": "_id", "as": "s"}}]}}
ITEMS_LOOKUP = {"$lookup": {"from": "order_items", "localField": "_id", "foreignField": "order_id", "as": "items",
                            "pipeline": [{"$sort": {"line_no": 1}}, PRODUCT_LOOKUP]}}
CUSTOMER_LOOKUP = {"$lookup": {"from": "customers", "localField": "customer_id", "foreignField": "_id", "as": "c"}}


def _shape(d: dict) -> dict:
    return {"order_id": d["_id"], "customer_id": d["customer_id"], "customer_name": d["c"][0]["name"],
            "status": d["status"], "created_at": M.norm_dt(d["created_at"]), "total": round(d["total"], 2),
            "items": [{"line_no": i["line_no"], "product_id": i["product_id"], "title": i["p"][0]["title"],
                       "category": i["p"][0]["cat"][0]["name"], "seller": i["p"][0]["s"][0]["name"],
                       "unit_price": i["unit_price"], "quantity": i["quantity"]} for i in d["items"]]}


class MongoReferenced:
    name = "referenced"
    engine = "mongo"

    def __init__(self):
        self.cl = M.client()
        self.db = self.cl.get_database(DB, write_concern=M.wc())

    def close(self):
        pass

    def setup(self) -> None:
        self.cl.drop_database(DB)
        self.db.orders.create_indexes([IndexModel([("customer_id", ASCENDING), ("created_at", ASCENDING)]),
                                       IndexModel([("created_at", ASCENDING)]), IndexModel([("status", ASCENDING)])])
        self.db.order_items.create_indexes([IndexModel([("order_id", ASCENDING), ("line_no", ASCENDING)], unique=True),
                                            IndexModel([("product_id", ASCENDING)])])
        self.db.products.create_indexes([IndexModel([("category_id", ASCENDING)]), IndexModel([("seller_id", ASCENDING)])])

    def load(self, ds, batch: int = 5000) -> None:
        self.setup()

        def ins(coll, docs):
            for i in range(0, len(docs), batch):
                self.db[coll].insert_many(docs[i:i + batch], ordered=False)
        ins("categories", [{"_id": int(i), "name": n} for i, n in ds.categories[["id", "name"]].itertuples(index=False)])
        ins("sellers", [{"_id": int(i), "name": n} for i, n in ds.sellers[["id", "name"]].itertuples(index=False)])
        ins("customers", [{"_id": int(i), "name": n, "email": e, "city": c}
                          for i, n, e, c in ds.customers[["id", "name", "email", "city"]].itertuples(index=False)])
        ins("products", [{"_id": int(i), "asin": a, "title": t, "price": float(p), "stock": int(s), "category_id": int(cg),
                          "seller_id": int(sl)} for i, a, t, p, s, cg, sl in
                         ds.products[["id", "asin", "title", "price", "stock", "category_id", "seller_id"]].itertuples(index=False)])
        ins("orders", [{"_id": int(i), "customer_id": int(c), "status": st, "created_at": ca.to_pydatetime(), "total": float(t)}
                       for i, c, st, ca, t in ds.orders[["id", "customer_id", "status", "created_at", "total"]].itertuples(index=False)])
        ins("order_items", [{"order_id": int(o), "line_no": int(l), "product_id": int(p), "quantity": int(q),
                             "unit_price": float(u)} for o, l, p, q, u in
                            ds.order_items[["order_id", "line_no", "product_id", "quantity", "unit_price"]].itertuples(index=False)])

    def _txn(self, fn):
        with self.cl.start_session() as s:
            return s.with_transaction(fn, write_concern=M.wc())

    # ------------------------------------------------------------- operations
    def place_order(self, order_id: int, customer_id: int, lines: list[tuple[int, int]], created_at: datetime) -> None:
        def fn(s):
            price = {p["_id"]: p["price"] for p in self.db.products.find({"_id": {"$in": [p for p, _ in lines]}},
                                                                          {"price": 1}, session=s)}
            total = round(sum(price[p] * q for p, q in lines), 2)
            self.db.orders.insert_one({"_id": order_id, "customer_id": customer_id, "status": "pending",
                                       "created_at": created_at, "total": total}, session=s)
            self.db.order_items.insert_many([{"order_id": order_id, "line_no": i + 1, "product_id": p, "quantity": q,
                                              "unit_price": price[p]} for i, (p, q) in enumerate(lines)], session=s)
        self._txn(fn)

    def read_order(self, order_id: int) -> dict | None:
        r = list(self.db.orders.aggregate([{"$match": {"_id": order_id}}, CUSTOMER_LOOKUP, ITEMS_LOOKUP]))
        return _shape(r[0]) if r else None

    def _recompute_totals(self, order_ids, s):
        for t in self.db.order_items.aggregate([{"$match": {"order_id": {"$in": list(order_ids)}}},
                                                {"$group": {"_id": "$order_id", "t": {"$sum": {"$multiply": ["$quantity", "$unit_price"]}}}}],
                                               session=s):
            self.db.orders.update_one({"_id": t["_id"]}, {"$set": {"total": round(t["t"], 2)}}, session=s)

    def update_order(self, order_id: int) -> None:
        def fn(s):
            self.db.order_items.update_one({"order_id": order_id, "line_no": 1}, {"$inc": {"quantity": 1}}, session=s)
            self._recompute_totals([order_id], s)
        self._txn(fn)

    def cancel_order(self, order_id: int) -> None:
        self.db.orders.update_one({"_id": order_id, "status": {"$ne": "cancelled"}}, {"$set": {"status": "cancelled"}})

    def order_history(self, customer_id: int, n: int = 10) -> list[dict]:
        return [_shape(d) for d in self.db.orders.aggregate([
            {"$match": {"customer_id": customer_id}}, {"$sort": {"created_at": -1, "_id": -1}}, {"$limit": n},
            CUSTOMER_LOOKUP, ITEMS_LOOKUP])]

    def price_update(self, product_id: int, new_price: float) -> None:
        def fn(s):
            self.db.products.update_one({"_id": product_id}, {"$set": {"price": new_price}}, session=s)
            oids = self.db.order_items.distinct("order_id", {"product_id": product_id}, session=s)
            pending = [o["_id"] for o in self.db.orders.find({"_id": {"$in": oids}, "status": "pending"}, {"_id": 1}, session=s)]
            if pending:
                self.db.order_items.update_many({"order_id": {"$in": pending}, "product_id": product_id},
                                                {"$set": {"unit_price": new_price}}, session=s)
                self._recompute_totals(pending, s)
        self._txn(fn)

    def top_sellers(self, since: datetime, n: int = 10) -> list[tuple]:
        r = self.db.orders.aggregate([
            {"$match": {"created_at": {"$gte": since}, "status": {"$ne": "cancelled"}}},
            {"$lookup": {"from": "order_items", "localField": "_id", "foreignField": "order_id", "as": "it"}},
            {"$unwind": "$it"}, {"$group": {"_id": "$it.product_id", "units": {"$sum": "$it.quantity"}}},
            {"$sort": {"units": -1, "_id": 1}}, {"$limit": n},
            {"$lookup": {"from": "products", "localField": "_id", "foreignField": "_id", "as": "p"}}])
        return [(d["_id"], d["p"][0]["title"], int(d["units"])) for d in r]

    # ------------------------------------------------------------- measurement
    def explain_pipeline(self, coll: str, pipeline: list) -> dict:
        return self.db.command("explain", {"aggregate": coll, "pipeline": pipeline, "cursor": {}}, verbosity="executionStats")

    def storage_bytes(self) -> dict:
        return M.storage_bytes(self.db)

    def io_counters(self) -> dict:
        return M.io_counters(self.db)

    def max_order_id(self) -> int:
        d = self.db.orders.find_one(sort=[("_id", DESCENDING)], projection={"_id": 1})
        return int(d["_id"]) if d else 0
