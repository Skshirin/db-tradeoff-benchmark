"""Case 1 - normalised (MySQL 8.4, InnoDB): six 3NF tables, foreign keys, B+-tree indexes.
Reads re-assemble orders with multi-table JOINs; writes are ACID transactions."""
from __future__ import annotations

import threading
from datetime import datetime
from decimal import Decimal

import pymysql

from ..config import MYSQL

DDL = [
    "SET FOREIGN_KEY_CHECKS=0",
    "DROP TABLE IF EXISTS order_items, orders, products, customers, sellers, categories",
    "SET FOREIGN_KEY_CHECKS=1",
    """CREATE TABLE categories (id INT PRIMARY KEY, name VARCHAR(120) NOT NULL) ENGINE=InnoDB""",
    """CREATE TABLE sellers (id INT PRIMARY KEY, name VARCHAR(120) NOT NULL) ENGINE=InnoDB""",
    """CREATE TABLE customers (id INT PRIMARY KEY, name VARCHAR(100) NOT NULL, email VARCHAR(100) NOT NULL,
         city VARCHAR(80) NOT NULL) ENGINE=InnoDB""",
    """CREATE TABLE products (id INT PRIMARY KEY, asin VARCHAR(16) NOT NULL, title VARCHAR(200) NOT NULL,
         price DECIMAL(10,2) NOT NULL, stock INT NOT NULL,
         category_id INT NOT NULL, seller_id INT NOT NULL,
         FOREIGN KEY (category_id) REFERENCES categories(id), FOREIGN KEY (seller_id) REFERENCES sellers(id),
         INDEX ix_products_category (category_id), INDEX ix_products_seller (seller_id)) ENGINE=InnoDB""",
    """CREATE TABLE orders (id BIGINT PRIMARY KEY, customer_id INT NOT NULL,
         status ENUM('pending','shipped','delivered','cancelled') NOT NULL, created_at DATETIME(3) NOT NULL,
         total DECIMAL(12,2) NOT NULL, FOREIGN KEY (customer_id) REFERENCES customers(id),
         INDEX ix_orders_customer_created (customer_id, created_at), INDEX ix_orders_created (created_at),
         INDEX ix_orders_status (status)) ENGINE=InnoDB""",
    """CREATE TABLE order_items (order_id BIGINT NOT NULL, line_no SMALLINT NOT NULL, product_id INT NOT NULL,
         quantity INT NOT NULL, unit_price DECIMAL(10,2) NOT NULL, PRIMARY KEY (order_id, line_no),
         FOREIGN KEY (order_id) REFERENCES orders(id), FOREIGN KEY (product_id) REFERENCES products(id),
         INDEX ix_items_product (product_id)) ENGINE=InnoDB""",
]

ORDER_COLS = ("SELECT o.id, o.customer_id, c.name, o.status, o.created_at, o.total, i.line_no, i.product_id, "
              "p.title, cat.name, s.name, i.unit_price, i.quantity FROM orders o "
              "JOIN customers c ON c.id = o.customer_id JOIN order_items i ON i.order_id = o.id "
              "JOIN products p ON p.id = i.product_id JOIN categories cat ON cat.id = p.category_id "
              "JOIN sellers s ON s.id = p.seller_id ")
READ_ORDER = ORDER_COLS + "WHERE o.id = %s ORDER BY i.line_no"
HISTORY = ("SELECT o.id, o.customer_id, c.name, o.status, o.created_at, o.total, i.line_no, i.product_id, "
           "p.title, cat.name, s.name, i.unit_price, i.quantity FROM "
           "(SELECT * FROM orders WHERE customer_id = %s ORDER BY created_at DESC, id DESC LIMIT %s) o "
           "JOIN customers c ON c.id = o.customer_id JOIN order_items i ON i.order_id = o.id "
           "JOIN products p ON p.id = i.product_id JOIN categories cat ON cat.id = p.category_id "
           "JOIN sellers s ON s.id = p.seller_id ORDER BY o.created_at DESC, o.id DESC, i.line_no")
TOP = ("SELECT i.product_id, p.title, SUM(i.quantity) AS units FROM orders o JOIN order_items i ON i.order_id = o.id "
       "JOIN products p ON p.id = i.product_id WHERE o.created_at >= %s AND o.status <> 'cancelled' "
       "GROUP BY i.product_id, p.title ORDER BY units DESC, i.product_id LIMIT %s")


def _f(x):
    return float(x) if isinstance(x, Decimal) else x


def _assemble(rows) -> list[dict]:
    out, cur = [], None
    for r in rows:
        if cur is None or cur["order_id"] != r[0]:
            cur = {"order_id": r[0], "customer_id": r[1], "customer_name": r[2], "status": r[3],
                   "created_at": r[4].replace(microsecond=r[4].microsecond // 1000 * 1000), "total": _f(r[5]), "items": []}
            out.append(cur)
        cur["items"].append({"line_no": r[6], "product_id": r[7], "title": r[8], "category": r[9], "seller": r[10],
                             "unit_price": _f(r[11]), "quantity": r[12]})
    return out


class MySQLNormalised:
    name = "normalised"
    engine = "mysql"

    def __init__(self, cfg: dict = MYSQL):
        self.cfg = cfg
        self._local = threading.local()

    # one connection per worker thread
    @property
    def conn(self) -> pymysql.connections.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = pymysql.connect(**self.cfg, autocommit=True)
            self._local.c = c
        return c

    def close(self):
        c = getattr(self._local, "c", None)
        if c:
            c.close()
            self._local.c = None

    # ------------------------------------------------------------- setup / load
    def setup(self) -> None:
        with self.conn.cursor() as cur:
            for s in DDL:
                cur.execute(s)

    def load(self, ds, batch: int = 5000) -> None:
        self.setup()
        c = self.conn
        with c.cursor() as cur:
            def ins(sql, rows):
                for i in range(0, len(rows), batch):
                    cur.executemany(sql, rows[i:i + batch])
            ins("INSERT INTO categories VALUES (%s,%s)", list(ds.categories[["id", "name"]].itertuples(index=False, name=None)))
            ins("INSERT INTO sellers VALUES (%s,%s)", list(ds.sellers[["id", "name"]].itertuples(index=False, name=None)))
            ins("INSERT INTO customers VALUES (%s,%s,%s,%s)",
                list(ds.customers[["id", "name", "email", "city"]].itertuples(index=False, name=None)))
            ins("INSERT INTO products VALUES (%s,%s,%s,%s,%s,%s,%s)",
                [(int(a), b, t, float(p), int(s), int(cg), int(sl)) for a, b, t, p, s, cg, sl in
                 ds.products[["id", "asin", "title", "price", "stock", "category_id", "seller_id"]].itertuples(index=False, name=None)])
            ins("INSERT INTO orders VALUES (%s,%s,%s,%s,%s)",
                [(int(i), int(cu), st, ca.to_pydatetime(), float(t)) for i, cu, st, ca, t in
                 ds.orders[["id", "customer_id", "status", "created_at", "total"]].itertuples(index=False, name=None)])
            ins("INSERT INTO order_items VALUES (%s,%s,%s,%s,%s)",
                [(int(o), int(l), int(p), int(q), float(u)) for o, l, p, q, u in
                 ds.order_items[["order_id", "line_no", "product_id", "quantity", "unit_price"]].itertuples(index=False, name=None)])
            cur.execute("ANALYZE TABLE categories, sellers, customers, products, orders, order_items")
            cur.fetchall()

    # ------------------------------------------------------------- operations
    def place_order(self, order_id: int, customer_id: int, lines: list[tuple[int, int]], created_at: datetime) -> None:
        c = self.conn
        c.begin()
        try:
            with c.cursor() as cur:
                ids = [p for p, _ in lines]
                cur.execute(f"SELECT id, price FROM products WHERE id IN ({','.join(['%s'] * len(ids))})", ids)
                price = {r[0]: r[1] for r in cur.fetchall()}
                total = sum(price[p] * q for p, q in lines)
                cur.execute("INSERT INTO orders VALUES (%s,%s,'pending',%s,%s)", (order_id, customer_id, created_at, total))
                cur.executemany("INSERT INTO order_items VALUES (%s,%s,%s,%s,%s)",
                                [(order_id, i + 1, p, q, price[p]) for i, (p, q) in enumerate(lines)])
            c.commit()
        except Exception:
            c.rollback()
            raise

    def read_order(self, order_id: int) -> dict | None:
        with self.conn.cursor() as cur:
            cur.execute(READ_ORDER, (order_id,))
            r = _assemble(cur.fetchall())
        return r[0] if r else None

    def update_order(self, order_id: int) -> None:
        c = self.conn
        c.begin()
        try:
            with c.cursor() as cur:
                cur.execute("UPDATE order_items SET quantity = quantity + 1 WHERE order_id = %s AND line_no = 1", (order_id,))
                cur.execute("UPDATE orders SET total = (SELECT SUM(quantity * unit_price) FROM order_items "
                            "WHERE order_id = %s) WHERE id = %s", (order_id, order_id))
            c.commit()
        except Exception:
            c.rollback()
            raise

    def cancel_order(self, order_id: int) -> None:
        with self.conn.cursor() as cur:
            cur.execute("UPDATE orders SET status = 'cancelled' WHERE id = %s AND status <> 'cancelled'", (order_id,))

    def order_history(self, customer_id: int, n: int = 10) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(HISTORY, (customer_id, n))
            return _assemble(cur.fetchall())

    def price_update(self, product_id: int, new_price: float) -> None:
        c = self.conn
        c.begin()
        try:
            with c.cursor() as cur:
                cur.execute("UPDATE products SET price = %s WHERE id = %s", (new_price, product_id))
                cur.execute("SELECT DISTINCT i.order_id FROM order_items i JOIN orders o ON o.id = i.order_id "
                            "WHERE i.product_id = %s AND o.status = 'pending'", (product_id,))
                oids = [r[0] for r in cur.fetchall()]
                if oids:
                    ph = ",".join(["%s"] * len(oids))
                    cur.execute(f"UPDATE order_items SET unit_price = %s WHERE product_id = %s AND order_id IN ({ph})",
                                [new_price, product_id, *oids])
                    cur.execute(f"UPDATE orders o SET total = (SELECT SUM(quantity * unit_price) FROM order_items i "
                                f"WHERE i.order_id = o.id) WHERE o.id IN ({ph})", oids)
            c.commit()
        except Exception:
            c.rollback()
            raise

    def top_sellers(self, since: datetime, n: int = 10) -> list[tuple]:
        with self.conn.cursor() as cur:
            cur.execute(TOP, (since, n))
            return [(r[0], r[1], int(r[2])) for r in cur.fetchall()]

    # ------------------------------------------------------------- measurement
    def explain(self, query: str, args) -> str:
        with self.conn.cursor() as cur:
            cur.execute("EXPLAIN ANALYZE " + query, args)
            return "\n".join(r[0] for r in cur.fetchall())

    def storage_bytes(self) -> dict:
        with self.conn.cursor() as cur:
            cur.execute("SET SESSION information_schema_stats_expiry = 0")   # no cached sizes
            cur.execute("ANALYZE TABLE orders, order_items, products, customers, sellers, categories")
            cur.fetchall()
            cur.execute("SELECT SUM(data_length), SUM(index_length) FROM information_schema.tables WHERE table_schema = DATABASE()")
            d, i = cur.fetchone()
        return {"data_bytes": int(d), "index_bytes": int(i), "total_bytes": int(d) + int(i)}

    def io_counters(self) -> dict:
        with self.conn.cursor() as cur:
            cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Innodb_data_written','Innodb_os_log_written',"
                        "'Innodb_pages_written','Binlog_bytes_written')")
            d = {k: int(v) for k, v in cur.fetchall()}
        return {"bytes_written": d.get("Innodb_data_written", 0) + d.get("Binlog_bytes_written", 0),
                "log_bytes_written": d.get("Innodb_os_log_written", 0), "raw": d}

    def max_order_id(self) -> int:
        with self.conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(id), 0) FROM orders")
            return int(cur.fetchone()[0])
