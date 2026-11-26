"""Aggregate benchmark runs and run the planned statistics.

Per configuration (design, tier, mix, clients) the median over repetitions is
reported. For each (tier, mix, clients) cell, and pooled over clients per
(tier, mix), the three designs are compared with:
  * Kruskal-Wallis H test (scipy)
  * Dunn post-hoc test with Holm correction (implemented here, tie-corrected)
  * Cliff's delta effect size for every pair
  * bootstrap 95% CI of each design's median (percentile method, 5000 resamples)

  python -m bench.analyse --grid pilot
Outputs: results/<grid>/analysis/{runs.csv, configs.csv, stats_*.csv, storage.csv, report.md}
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DESIGN_ORDER = ["normalised", "referenced", "embedded"]


# ---------------------------------------------------------------- statistics
def cliffs_delta(x, y) -> float:
    """P(X > Y) - P(X < Y); |d| < .147 negligible, < .33 small, < .474 medium, else large."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) == 0 or len(y) == 0:
        return float("nan")
    gt = (x[:, None] > y[None, :]).sum()
    lt = (x[:, None] < y[None, :]).sum()
    return float((gt - lt) / (len(x) * len(y)))


def cliffs_label(d: float) -> str:
    a = abs(d)
    return "negligible" if a < 0.147 else "small" if a < 0.33 else "medium" if a < 0.474 else "large"


def holm(p: list[float]) -> list[float]:
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for k, i in enumerate(order):
        running = max(running, (m - k) * p[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


def dunn(groups: dict[str, list[float]]) -> list[dict]:
    """Dunn (1964) pairwise z tests on the pooled ranks, tie-corrected, Holm-adjusted."""
    names = [g for g in groups if len(groups[g])]
    allv = np.concatenate([np.asarray(groups[g], float) for g in names])
    n = len(allv)
    ranks = stats.rankdata(allv)
    _, counts = np.unique(allv, return_counts=True)
    tie = (counts ** 3 - counts).sum() / (12 * (n - 1))
    mean_rank, sizes, pos = {}, {}, 0
    for g in names:
        k = len(groups[g])
        mean_rank[g], sizes[g] = ranks[pos:pos + k].mean(), k
        pos += k
    rows = []
    for a, b in itertools.combinations(names, 2):
        se = np.sqrt((n * (n + 1) / 12 - tie) * (1 / sizes[a] + 1 / sizes[b]))
        z = (mean_rank[a] - mean_rank[b]) / se if se > 0 else 0.0
        rows.append({"a": a, "b": b, "z": float(z), "p": float(2 * stats.norm.sf(abs(z)))})
    for r, pa in zip(rows, holm([r["p"] for r in rows])):
        r["p_holm"] = pa
    return rows


def boot_ci_median(x, n_boot: int = 5000, seed: int = 0) -> tuple[float, float]:
    x = np.asarray(x, float)
    if len(x) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    meds = np.median(rng.choice(x, size=(n_boot, len(x)), replace=True), axis=1)
    return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def compare(df: pd.DataFrame, metric: str) -> tuple[dict, list[dict]]:
    groups = {d: df.loc[df.design == d, metric].dropna().tolist() for d in DESIGN_ORDER}
    groups = {k: v for k, v in groups.items() if v}
    out = {"metric": metric, **{f"n_{k}": len(v) for k, v in groups.items()}}
    for k, v in groups.items():
        lo, hi = boot_ci_median(v)
        out[f"median_{k}"], out[f"ci_lo_{k}"], out[f"ci_hi_{k}"] = float(np.median(v)), lo, hi
    pairs = []
    if len(groups) >= 2 and all(len(v) >= 2 for v in groups.values()):
        allv = np.concatenate(list(groups.values()))
        if np.ptp(allv) > 0:
            h, p = stats.kruskal(*groups.values())
            out["kw_H"], out["kw_p"] = float(h), float(p)
            for r in dunn(groups):
                d = cliffs_delta(groups[r["a"]], groups[r["b"]])
                pairs.append({**r, "metric": metric, "cliffs_delta": d, "effect": cliffs_label(d)})
    return out, pairs


# ---------------------------------------------------------------- loading
def load_runs(grid: str) -> pd.DataFrame:
    rows = []
    for f in sorted((ROOT / "results" / grid / "runs").glob("*.json")):
        r = json.loads(f.read_text())
        la, lr, lw = r["latency_all"], r["latency_reads"], r["latency_writes"]
        rows.append({
            "file": f.name, "design": r["design"], "tier": r["tier"], "mix": r["mix"], "clients": r["clients"],
            "rep": int(f.stem.split("__r")[-1]), "target_rate": r["target_rate"],
            "throughput": r["throughput_ops_s"], "errors": sum(r["errors"].values()),
            "p50_ms": la.get("p50_ms"), "p95_ms": la.get("p95_ms"), "p99_ms": la.get("p99_ms"),
            "p99_9_ms": la.get("p99_9_ms"), "max_ms": la.get("max_ms"),
            "read_p50_ms": lr.get("p50_ms"), "read_p99_ms": lr.get("p99_ms"),
            "write_p50_ms": lw.get("p50_ms"), "write_p99_ms": lw.get("p99_ms"),
            "bytes_per_write": r["bytes_written_per_write_op"],
            "cpu_pct_mean": r["container"].get("cpu_pct_mean"), "mem_mib_max": r["container"].get("mem_mib_max"),
            "dispatcher_late": r["dispatcher_late_ops"], "energy_j_per_1000": r["energy_j_per_1000_ops"],
        })
    return pd.DataFrame(rows)


def _fmt(v) -> str:
    if isinstance(v, (float, np.floating)):
        if pd.isna(v):
            return ""
        if abs(v) >= 1000:
            return f"{v:,.0f}"
        if abs(v) < 0.001 and v != 0:
            return f"{v:.1e}"
        return f"{v:.3g}"
    return "" if v is None else str(v)


def load_ops(grid: str) -> pd.DataFrame:
    rows = []
    for f in sorted((ROOT / "results" / grid / "runs").glob("*.json")):
        r = json.loads(f.read_text())
        for op, sv in r["service_by_op"].items():
            if sv.get("count"):
                rows.append({"design": r["design"], "tier": r["tier"], "mix": r["mix"], "clients": r["clients"],
                             "op": op, "service_p50_ms": sv["p50_ms"], "service_p99_ms": sv["p99_ms"],
                             "latency_p99_ms": r["latency_by_op"][op]["p99_ms"]})
    return pd.DataFrame(rows)


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = [_fmt(v) for v in r]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(grid: str) -> Path:
    base = ROOT / "results" / grid
    out = base / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    runs = load_runs(grid)
    if runs.empty:
        raise SystemExit(f"no runs under {base / 'runs'}")
    runs.to_csv(out / "runs.csv", index=False)
    keys = ["tier", "mix", "clients", "design"]
    metrics = ["throughput", "p50_ms", "p95_ms", "p99_ms", "p99_9_ms", "read_p99_ms", "write_p99_ms",
               "bytes_per_write", "cpu_pct_mean", "mem_mib_max", "errors", "dispatcher_late"]
    cfg = runs.groupby(keys)[metrics].median().reset_index()
    cfg["reps"] = runs.groupby(keys).size().values
    cfg["design"] = pd.Categorical(cfg.design, DESIGN_ORDER)
    cfg = cfg.sort_values(keys).reset_index(drop=True)
    cfg.to_csv(out / "configs.csv", index=False)

    cell_rows, cell_pairs, pool_rows, pool_pairs = [], [], [], []
    for (tier, mix, c), g in runs.groupby(["tier", "mix", "clients"]):
        for m in ("p50_ms", "p99_ms", "p99_9_ms"):
            o, p = compare(g, m)
            cell_rows.append({"tier": tier, "mix": mix, "clients": c, **o})
            cell_pairs += [{"tier": tier, "mix": mix, "clients": c, **x} for x in p]
    for (tier, mix), g in runs.groupby(["tier", "mix"]):
        for m in ("p50_ms", "p99_ms", "p99_9_ms", "bytes_per_write", "cpu_pct_mean"):
            o, p = compare(g, m)
            pool_rows.append({"tier": tier, "mix": mix, "clients": "pooled", **o})
            pool_pairs += [{"tier": tier, "mix": mix, "clients": "pooled", **x} for x in p]
    pd.DataFrame(cell_rows).to_csv(out / "stats_cells.csv", index=False)
    pd.DataFrame(cell_pairs).to_csv(out / "stats_cells_pairs.csv", index=False)
    pd.DataFrame(pool_rows).to_csv(out / "stats_pooled.csv", index=False)
    pairs_df = pd.DataFrame(pool_pairs)
    pairs_df.to_csv(out / "stats_pooled_pairs.csv", index=False)

    st = pd.DataFrame([json.loads(f.read_text()) for f in sorted((base / "storage").glob("*.json"))])
    if not st.empty:
        st["total_mib"] = st.total_bytes / 2 ** 20
        st["data_mib"] = st.data_bytes / 2 ** 20
        st["index_mib"] = st.index_bytes / 2 ** 20
        st = st[["design", "tier", "load_s", "data_mib", "index_mib", "total_mib"]]
        st.to_csv(out / "storage.csv", index=False)

    n_reps = runs.groupby(keys).size()
    rep = [f"# Benchmark analysis - grid `{grid}`", "",
           f"Runs: {len(runs)}; configurations: {len(n_reps)}; repetitions per configuration: "
           f"{n_reps.min()}-{n_reps.max()}; offered load: {', '.join(f'{x:g}' for x in sorted(runs.target_rate.unique()))} ops/s; "
           f"errors in all runs: {int(runs.errors.sum())}.", "",
           "Medians over repetitions. Latency is measured from the intended (scheduled) start time, "
           "so it includes queueing (open loop). Energy was not measured (no RAPL on the host).",
           "`dispatcher_late` = operations the client released more than 50 ms after their scheduled time "
           "(client-side contention; their extra delay is included in the latency).",
           "`bytes_per_write` = engine bytes written in the window / write operations completed; with few writes "
           "(read_heavy) background flushing dominates and the value is not a per-operation cost.", ""]
    if not st.empty:
        rep += ["## Storage after load", "", md_table(st), ""]
    for tier in cfg.tier.unique():
        rep += [f"## Tier `{tier}`", ""]
        t = cfg[cfg.tier == tier][["mix", "clients", "design", "throughput", "p50_ms", "p99_ms", "p99_9_ms",
                                   "bytes_per_write", "cpu_pct_mean", "dispatcher_late", "reps"]]
        rep += [md_table(t), ""]
    if not pairs_df.empty:
        rep += ["## Pairwise comparisons pooled over client counts (Dunn-Holm, Cliff's delta)", "",
                "Positive delta: first design has the larger value (for latency: slower).", ""]
        sel = pairs_df[pairs_df.metric.isin(["p50_ms", "p99_ms", "bytes_per_write"])][
            ["tier", "mix", "metric", "a", "b", "z", "p_holm", "cliffs_delta", "effect"]]
        rep += [md_table(sel), ""]
    ops = load_ops(grid)
    if not ops.empty:
        ops.to_csv(out / "ops.csv", index=False)
        piv = (ops.groupby(["tier", "op", "design"]).service_p50_ms.median().unstack("design")
               .reindex(columns=[d for d in DESIGN_ORDER if d in ops.design.unique()]).reset_index())
        rep += ["## Per-operation service time (median of per-run p50, ms; all mixes and client counts)", "",
                "Service time = completion - actual start (excludes queueing in the client).", "",
                md_table(piv), ""]
    kw = pd.DataFrame(pool_rows)
    if "kw_p" in kw:
        rep += ["## Kruskal-Wallis (pooled over client counts)", "",
                md_table(kw[["tier", "mix", "metric", "kw_H", "kw_p"]]), ""]
    (out / "report.md").write_text("\n".join(rep))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="pilot")
    print(main(ap.parse_args().grid))
