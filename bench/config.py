"""Connection settings (environment variables override)."""
import os

MYSQL = dict(host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "33061")),
             user=os.getenv("MYSQL_USER", "root"), password=os.getenv("MYSQL_PASSWORD", "bench"),
             database=os.getenv("MYSQL_DB", "shop"))
MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27018/?directConnection=true")
# durability aligned with MySQL innodb_flush_log_at_trx_commit=1 + sync_binlog=1:
# acknowledged by the (single-node) majority after the journal is flushed
MONGO_WRITE_CONCERN = dict(w="majority", j=True)
