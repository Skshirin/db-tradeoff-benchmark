"""Short end-to-end harness runs against the live databases (needs both containers)."""
from __future__ import annotations

import pytest
from hdrh.histogram import HdrHistogram

from bench import harness


@pytest.mark.parametrize("design", ["normalised", "referenced", "embedded"])
def test_harness_short_run(loaded, baseline, design, tmp_path):
    out = tmp_path / f"{design}.json"
    r = harness.run(design, baseline, "balanced", clients=4, rate=50, duration=3, warmup=1, seed=11, out=out)
    assert out.exists()
    assert r["errors"] == {}
    assert r["measured_completed_in_window"] > 50          # ~150 expected at 50 ops/s for 3 s
    la = r["latency_all"]
    assert 0 < la["p50_ms"] <= la["p99_ms"] <= la["max_ms"]
    # open loop: latency (from intended start) is never below service time for the same op
    for op, s in r["service_by_op"].items():
        assert r["latency_by_op"][op]["p50_ms"] >= s["p50_ms"] * 0.99
    assert r["bytes_written"] > 0 and r["bytes_written_per_write_op"] > 0
    assert r["storage_after"]["total_bytes"] > 0
    h = HdrHistogram.decode(r["hdr"]["all"].encode())
    assert h.get_total_count() == la["count"]
    assert r["energy_j"] is None or r["energy_j"] >= 0
