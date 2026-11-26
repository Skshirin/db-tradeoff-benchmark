"""Read-only environment check: Python version, required packages, MySQL and MongoDB connectivity.

  python scripts/check_env.py
Exits with code 1 if anything is missing or unreachable. Changes nothing.
"""
import sys
from importlib import import_module, metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# distribution name -> import name
PACKAGES = {"PyMySQL": "pymysql", "cryptography": "cryptography", "pymongo": "pymongo",
            "hdrhistogram": "hdrh", "numpy": "numpy", "pandas": "pandas", "pyarrow": "pyarrow",
            "scipy": "scipy", "Faker": "faker", "huggingface_hub": "huggingface_hub",
            "pytest": "pytest", "matplotlib": "matplotlib"}
ok = True
print(f"Python {sys.version.split()[0]}  ({sys.executable})")
if sys.version_info < (3, 11):
    print("  FAIL  Python 3.11 or newer is required")
    ok = False
for dist, mod in PACKAGES.items():
    try:
        import_module(mod)
        print(f"  OK    {dist:<16} {metadata.version(dist)}")
    except Exception as exc:  # noqa: BLE001
        print(f"  FAIL  {dist:<16} {type(exc).__name__}: {exc}")
        ok = False

try:
    import pymysql
    from bench.config import MYSQL
    c = pymysql.connect(**MYSQL, connect_timeout=5)
    with c.cursor() as cur:
        cur.execute("SELECT VERSION()")
        print(f"  OK    MySQL {cur.fetchone()[0]} at {MYSQL['host']}:{MYSQL['port']} (database {MYSQL['database']})")
    c.close()
except Exception as exc:  # noqa: BLE001
    print(f"  FAIL  MySQL: {type(exc).__name__}: {exc}")
    ok = False

try:
    from pymongo import MongoClient
    from bench.config import MONGO_URI
    m = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    hello = m.admin.command("hello")
    print(f"  OK    MongoDB {m.server_info()['version']} at {MONGO_URI} "
          f"(replica set {hello.get('setName')}, writable primary: {hello.get('isWritablePrimary')})")
    if not hello.get("isWritablePrimary"):
        ok = False
except Exception as exc:  # noqa: BLE001
    print(f"  FAIL  MongoDB: {type(exc).__name__}: {exc}")
    ok = False

print("ENVIRONMENT OK" if ok else "ENVIRONMENT HAS PROBLEMS (see FAIL lines above)")
sys.exit(0 if ok else 1)
