"""Figures from results/<grid>/analysis/configs.csv (run bench.analyse first).

  python -m bench.plots --grid pilot      -> results/<grid>/analysis/p99_by_clients.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STYLE = {"normalised": ("#2a78d6", "o", "MySQL normalised"),
         "referenced": ("#eb6834", "s", "MongoDB referenced"),
         "embedded": ("#1baf7a", "^", "MongoDB embedded")}
MIXES = ["read_heavy", "balanced", "write_heavy"]


def main(grid: str, metric: str = "p99_ms") -> Path:
    an = ROOT / "results" / grid / "analysis"
    cfg = pd.read_csv(an / "configs.csv")
    tiers = [t for t in ("baseline", "medium", "enterprise") if t in set(cfg.tier)]
    fig, axes = plt.subplots(len(tiers), 3, figsize=(12, 3.6 * len(tiers)), sharey=True, squeeze=False)
    for i, tier in enumerate(tiers):
        for j, mix in enumerate(MIXES):
            ax = axes[i][j]
            for d, (col, mk, label) in STYLE.items():
                s = cfg[(cfg.tier == tier) & (cfg["mix"] == mix) & (cfg.design == d)].sort_values("clients")
                if s.empty:
                    continue
                ax.plot(s.clients.astype(str), s[metric], color=col, marker=mk, markersize=8, linewidth=2,
                        label=label, markeredgecolor="white", markeredgewidth=1.5)
            ax.set_yscale("log")
            ax.set_title(f"{tier} · {mix.replace('_', '-')}", fontsize=10, color="#222")
            ax.grid(axis="y", color="#e6e6e3", linewidth=0.8)
            ax.spines[["top", "right"]].set_visible(False)
            ax.tick_params(colors="#555", labelsize=8)
            if j == 0:
                ax.set_ylabel(f"{metric.replace('_ms', '')} latency (ms, log)", fontsize=9, color="#333")
            if i == len(tiers) - 1:
                ax.set_xlabel("concurrent clients", fontsize=9, color="#333")
            ax.set_xlim(-0.3, 2.3)
    h, l = axes[0][0].get_legend_handles_labels()
    title_suffix = "full production" if grid == "full" else grid
    fig.suptitle(f"{metric.replace('_ms', '')} latency at 200 ops/s offered load ({title_suffix}, median of 2 reps)",
                 y=0.995, fontsize=11)
    fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 0.965), ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    out = an / f"{metric.replace('_ms', '')}_by_clients.png"
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default="pilot")
    a = ap.parse_args()
    for m in ("p50_ms", "p99_ms"):
        print(main(a.grid, m))
