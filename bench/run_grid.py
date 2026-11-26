"""Run a grid of benchmark configurations (design x tier x mix x clients x repetition).

Fairness rules applied here:
  * only ONE database container runs during a measurement (the other is stopped);
  * only the design under test is loaded (the other MongoDB design's database is dropped);
  * every (design, tier, mix) block starts from a fresh load of the same tier;
  * runs inside a block are executed in a seeded random order;
  * storage footprint is recorded right after each load (after a checkpoint).

Results: results/<grid>/runs/<design>__<tier>__<mix>__c<clients>__r<rep>.json
         results/<grid>/storage/<design>__<tier>.json
Existing run files are skipped, so an interrupted grid can be resumed.

  python -m bench.run_grid --grid pilot --tiers baseline medium --clients 8 32 128 --reps 2 \
      --rate 200 --duration 20 --warmup 5
  python -m bench.run_grid --probe --tiers medium --mixes balanced write_heavy --clients 32
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import subprocess
import time
from pathlib import Path

from . import generator, harness
from .designs import DESIGNS
from .designs import _mongo_common as M

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "docker" / "docker-compose.yml")]
SERVICE = {"mysql": "mysql", "mongo": "mongo"}
MONGO_DBS = {"referenced": "shop_ref", "embedded": "shop_emb"}


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def use_engine(engine: str) -> None:
    other = "mongo" if engine == "mysql" else "mysql"
    subprocess.run(COMPOSE + ["stop", SERVICE[other]], check=True, capture_output=True)
    subprocess.run(COMPOSE + ["up", "-d", "--wait", SERVICE[engine]], check=True, capture_output=True)
    if engine == "mongo":           # wait until the replica-set primary accepts majority writes
        for _ in range(60):
            try:
                if M.client().admin.command("hello").get("isWritablePrimary"):
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1)


def fresh_load(design_name: str, ds) -> dict:
    d = DESIGNS[design_name]()
    if d.engine == "mongo":
        for other, db in MONGO_DBS.items():
            if other != design_name:
                M.client().drop_database(db)
    t = time.perf_counter()
    d.load(ds)
    load_s = time.perf_counter() - t
    if d.engine == "mongo":
        M.client().admin.command("fsync")          # checkpoint so storageSize is current
    st = d.storage_bytes()
    d.close()
    return {"design": design_name, "tier": ds.tier, "load_s": round(load_s, 2), **st}


def grid(a) -> None:
    out = ROOT / "results" / a.grid
    (out / "runs").mkdir(parents=True, exist_ok=True)
    (out / "storage").mkdir(parents=True, exist_ok=True)
    (out / "grid_config.json").write_text(json.dumps(vars(a), indent=1, default=str))
    rnd = random.Random(a.seed)
    designs = sorted(a.designs, key=lambda x: DESIGNS[x].engine == "mongo")   # group by engine
    for design_name in designs:
        engine = DESIGNS[design_name].engine
        use_engine(engine)
        for tier in a.tiers:
            ds = generator.load(tier)
            mixes = list(a.mixes)
            rnd.shuffle(mixes)
            for mix in mixes:
                runs = [(c, r) for c, r in itertools.product(a.clients, range(1, a.reps + 1))
                        if not (out / "runs" / f"{design_name}__{tier}__{mix}__c{c}__r{r}.json").exists()]
                if not runs:
                    continue
                st = fresh_load(design_name, ds)
                sp = out / "storage" / f"{design_name}__{tier}.json"
                if not sp.exists():
                    sp.write_text(json.dumps(st, indent=1))
                log(f"loaded {design_name}/{tier} in {st['load_s']}s; block {mix}: {len(runs)} runs")
                rnd.shuffle(runs)
                for c, r in runs:
                    f = out / "runs" / f"{design_name}__{tier}__{mix}__c{c}__r{r}.json"
                    seed = 1000 * r + c
                    res = harness.run(design_name, ds, mix, c, a.rate, a.duration, a.warmup, seed=seed,
                                      out=f, label=a.grid)
                    la = res["latency_all"]
                    log(f"  {f.stem}: {res['throughput_ops_s']} ops/s p50={la.get('p50_ms')} "
                        f"p99={la.get('p99_ms')} p99.9={la.get('p99_9_ms')} err={sum(res['errors'].values())}")
    log("grid done")


def probe(a) -> None:
    """Step the offered load up until a design stops keeping up (capacity estimate)."""
    out = ROOT / "results" / a.grid / "probe"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for design_name in sorted(a.designs, key=lambda x: DESIGNS[x].engine == "mongo"):
        use_engine(DESIGNS[design_name].engine)
        for tier in a.tiers:
            ds = generator.load(tier)
            for mix in a.mixes:
                fresh_load(design_name, ds)
                for rate in a.rates:
                    c = a.clients[0]
                    res = harness.run(design_name, ds, mix, c, rate, a.duration, a.warmup, seed=7,
                                      out=out / f"{design_name}__{tier}__{mix}__c{c}__rate{rate}.json", label="probe")
                    p99 = res["latency_all"].get("p99_ms")
                    ok = res["throughput_ops_s"] >= 0.95 * rate and (p99 or 1e9) < a.slo_ms
                    rows.append({"design": design_name, "tier": tier, "mix": mix, "clients": c, "rate": rate,
                                 "throughput": res["throughput_ops_s"], "p99_ms": p99, "keeps_up": ok})
                    log(f"probe {design_name}/{tier}/{mix} rate={rate}: {res['throughput_ops_s']} ops/s p99={p99} ok={ok}")
                    if not ok:
                        break
    (out / "probe_summary.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="pilot")
    ap.add_argument("--designs", nargs="+", default=list(DESIGNS), choices=list(DESIGNS))
    ap.add_argument("--tiers", nargs="+", default=["baseline", "medium"])
    ap.add_argument("--mixes", nargs="+", default=["read_heavy", "balanced", "write_heavy"])
    ap.add_argument("--clients", nargs="+", type=int, default=[8, 32, 128])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--rate", type=float, default=200)
    ap.add_argument("--duration", type=float, default=20)
    ap.add_argument("--warmup", type=float, default=5)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--rates", nargs="+", type=float, default=[100, 200, 400, 800, 1600])
    ap.add_argument("--slo-ms", type=float, default=200)
    args = ap.parse_args()
    probe(args) if args.probe else grid(args)
