"""Shared MongoDB helpers (client with aligned durability, storage and I/O counters)."""
from __future__ import annotations

from functools import lru_cache

from pymongo import MongoClient, WriteConcern

from ..config import MONGO_URI, MONGO_WRITE_CONCERN


@lru_cache(maxsize=4)
def client(uri: str = MONGO_URI) -> MongoClient:
    # one pooled, thread-safe client per process (pymongo is thread-safe)
    return MongoClient(uri, maxPoolSize=300, w=MONGO_WRITE_CONCERN["w"], journal=MONGO_WRITE_CONCERN["j"])


def wc():
    return WriteConcern(**MONGO_WRITE_CONCERN)


def storage_bytes(db) -> dict:
    s = db.command("dbStats")
    return {"data_bytes": int(s["storageSize"]), "index_bytes": int(s["indexSize"]),
            "total_bytes": int(s["storageSize"] + s["indexSize"]), "logical_data_bytes": int(s["dataSize"])}


def io_counters(db) -> dict:
    st = db.client.admin.command("serverStatus")
    wt = st["wiredTiger"]
    blk = int(wt["block-manager"]["bytes written"])
    log = int(wt.get("log", {}).get("log bytes written", 0))
    return {"bytes_written": blk + log, "log_bytes_written": log, "raw": {"block_bytes_written": blk, "log_bytes_written": log}}


def norm_dt(d):
    return d.replace(microsecond=d.microsecond // 1000 * 1000, tzinfo=None)
