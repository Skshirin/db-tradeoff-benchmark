"""Open-loop concurrent benchmark harness.

* Arrivals follow a Poisson process at the target rate (ops/s), generated
  independently of how fast the database answers (open loop).
* A dispatcher releases each operation at its intended time; `clients`
  worker threads (one connection each) execute them.
* Latency = completion time - INTENDED start time, so queueing caused by a
  slow database is included (no coordinated omission). Service time
  (completion - actual start) is recorded too.
* HdrHistogram (1 us .. 120 s, 3 significant digits) per operation type.
* A warm-up period runs before the measurement window and is not recorded.

  python -m bench.harness --design embedded --tier baseline --mix balanced --clients 32 --rate 300 --duration 30
"""
from __future__ import annotations

import argparse
import json
import platform
import queue
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
# pyrefly: ignore[missing-import]
from hdrh.histogram import HdrHistogram

from . import generator, telemetry
from .designs import DESIGNS
from .workload import READS, Workload

PCTS = (50, 90, 95, 99, 99.9)
CONTAINERS = {"mysql": "dbt-mysql", "mongo": "dbt-mongo"}


def _hist():
    return HdrHistogram(1, 120_000_000, 3)


def _summ(h: HdrHistogram) -> dict:
    if h.get_total_count() == 0:
        return {"count": 0}
    return {"count": h.get_total_count(), "mean_ms": round(h.get_mean_value() / 1000, 3),
            **{f"p{str(p).replace('.', '_')}_ms": round(h.get_value_at_percentile(p) / 1000, 3) for p in PCTS},
            "max_ms": round(h.get_max_value() / 1000, 3)}


def _enc(h: HdrHistogram) -> str | None:
    return h.encode().decode() if h.get_total_count() else None


def run(design_name: str, ds, mix: str, clients: int, rate: float, duration: float, warmup: float,
        seed: int = 1, out: Path | None = None, label: str = "") -> dict:
    design = DESIGNS[design_name]()
    wl = Workload(ds, mix, seed, first_new_order_id=design.max_order_id() + 1)
    rng = np.random.default_rng(seed + 1000)
    total_t = warmup + duration
    n_ops = int(rate * total_t * 1.2) + 10
    times = np.cumsum(rng.exponential(1.0 / rate, n_ops))
    times = times[times < total_t]
    ops = [wl.next() for _ in range(len(times))]
    q: queue.Queue = queue.Queue()
    lat = defaultdict(_hist)       # per-op latency (from intended start)
    svc = defaultdict(_hist)       # per-op service time
    lat_all, lat_reads, lat_writes = _hist(), _hist(), _hist()
    errors: Counter = Counter()
    err_examples: dict = {}
    lock = threading.Lock()
    done_in_window = Counter()
    t0 = [0.0]

    def worker():
        local = []
        while True:
            item = q.get()
            if item is None:
                break
            t_int, op = item
            t_start = time.perf_counter()
            ok = True
            try:
                getattr(design, op.name)(*op.args)
            except Exception as exc:  # noqa: BLE001 - every failure is counted, none hidden
                ok = False
                with lock:
                    errors[op.name] += 1
                    err_examples.setdefault(op.name, f"{type(exc).__name__}: {exc}"[:200])
            t_end = time.perf_counter()
            local.append((op.name, t_int, t_start, t_end, ok))
        with lock:
            for name, t_int, t_start, t_end, ok in local:
                if t_int < t0[0] + warmup or not ok:
                    continue
                l_us = max(1, int((t_end - t_int) * 1e6))
                lat[name].record_value(min(l_us, 120_000_000))
                svc[name].record_value(min(max(1, int((t_end - t_start) * 1e6)), 120_000_000))
                lat_all.record_value(min(l_us, 120_000_000))
                (lat_reads if name in READS else lat_writes).record_value(min(l_us, 120_000_000))
                if t_end <= t0[0] + total_t:
                    done_in_window[name] += 1
        design.close()

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(clients)]
    for t in threads:
        t.start()
    container = CONTAINERS[design.engine]
    stats = None
    io0 = st0 = e0 = None
    t0[0] = time.perf_counter() + 0.2
    late = 0
    for i, (dt, op) in enumerate(zip(times, ops)):
        t_int = t0[0] + dt
        if stats is None and t_int >= t0[0] + warmup:
            stats = telemetry.DockerStats(container).start()
            io0, e0 = design.io_counters(), telemetry.rapl_uj()
        now = time.perf_counter()
        if t_int > now:
            time.sleep(t_int - now)
        elif now - t_int > 0.05:
            late += 1                     # dispatcher itself fell behind (client-side limit)
        q.put((t_int, op))
    t_sched_end = time.perf_counter()
    backlog = q.qsize()
    for _ in threads:
        q.put(None)
    for t in threads:
        t.join(timeout=300)
    io1, e1 = design.io_counters(), telemetry.rapl_uj()
    res_stats = stats.stop() if stats else {}
    n_writes = sum(c for n, c in done_in_window.items() if n not in READS)
    n_meas = sum(done_in_window.values())
    bytes_written = io1["bytes_written"] - io0["bytes_written"] if io0 else None
    energy_j = (e1 - e0) / 1e6 if (e0 is not None and e1 is not None) else None
    result = {
        "label": label, "design": design_name, "engine": design.engine, "tier": ds.tier, "mix": mix,
        "clients": clients, "target_rate": rate, "duration_s": duration, "warmup_s": warmup, "seed": seed,
        "scheduled_ops": len(ops), "measured_completed_in_window": n_meas,
        "throughput_ops_s": round(n_meas / duration, 1),
        "errors": dict(errors), "error_examples": err_examples,
        "dispatcher_late_ops": late, "backlog_at_schedule_end": backlog,
        "drain_s": round(time.perf_counter() - t_sched_end, 2),
        "latency_all": _summ(lat_all), "latency_reads": _summ(lat_reads), "latency_writes": _summ(lat_writes),
        "latency_by_op": {k: _summ(v) for k, v in sorted(lat.items())},
        # full latency distributions (HdrHistogram compressed base64) for later re-analysis
        "hdr": {"all": _enc(lat_all), "reads": _enc(lat_reads), "writes": _enc(lat_writes)},
        "service_by_op": {k: _summ(v) for k, v in sorted(svc.items())},
        "bytes_written": bytes_written,
        "bytes_written_per_write_op": round(bytes_written / n_writes, 1) if (bytes_written is not None and n_writes) else None,
        "energy_j": energy_j, "energy_j_per_1000_ops": round(energy_j / n_meas * 1000, 3) if (energy_j and n_meas) else None,
        "energy_note": None if telemetry.RAPL else "Intel RAPL not exposed on this host - energy not measured",
        "container": res_stats, "storage_after": design.storage_bytes(),
        "host": {"python": platform.python_version(), "platform": platform.platform()},
        "finished": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=1, default=str))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True, choices=list(DESIGNS))
    ap.add_argument("--tier", default="baseline")
    ap.add_argument("--mix", default="balanced")
    ap.add_argument("--clients", type=int, default=16)
    ap.add_argument("--rate", type=float, default=200)
    ap.add_argument("--duration", type=float, default=30)
    ap.add_argument("--warmup", type=float, default=10)
    ap.add_argument("--load", action="store_true", help="(re)load the tier into the design first")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    ds = generator.load(a.tier)
    if a.load:
        DESIGNS[a.design]().load(ds)
    r = run(a.design, ds, a.mix, a.clients, a.rate, a.duration, a.warmup, out=a.out)
    print(json.dumps({k: r[k] for k in ("design", "mix", "clients", "target_rate", "throughput_ops_s", "errors",
                                        "latency_all", "bytes_written_per_write_op", "container")}, indent=1))
