"""Resource telemetry during a measurement window.

* Container CPU % and memory from `docker stats` (streamed, about 1 sample/s).
  The proposal's Prometheus + cAdvisor stack is provided in docker-compose
  (profile "monitoring") but is not needed for these numbers.
* Energy from Intel RAPL (/sys/class/powercap/intel-rapl:*/energy_uj) when the
  host exposes it; otherwise reported as unavailable (None), never estimated.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from pathlib import Path

RAPL = sorted(Path("/sys/class/powercap").glob("intel-rapl:[0-9]*/energy_uj")) if Path("/sys/class/powercap").exists() else []


def rapl_uj() -> int | None:
    if not RAPL:
        return None
    try:
        return sum(int(p.read_text()) for p in RAPL)
    except OSError:
        return None


def _mem_mib(s: str) -> float:
    m = re.match(r"([\d.]+)\s*([KMG]i?B)", s)
    if not m:
        return float("nan")
    v, u = float(m.group(1)), m.group(2)
    return v * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "KB": 1 / 1024, "MB": 1, "GB": 1024}.get(u, 1)


class DockerStats:
    def __init__(self, container: str):
        self.container = container
        self.samples: list[dict] = []
        self._p = None
        self._t = None

    def start(self):
        self._p = subprocess.Popen(["docker", "stats", "--format", "{{json .}}", self.container],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

        def read():
            for line in self._p.stdout:
                line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()
                if not line.startswith("{"):
                    continue
                try:
                    d = json.loads(line)
                    self.samples.append({"cpu_pct": float(d["CPUPerc"].rstrip("%")),
                                         "mem_mib": _mem_mib(d["MemUsage"].split("/")[0].strip())})
                except (ValueError, KeyError):
                    pass
        self._t = threading.Thread(target=read, daemon=True)
        self._t.start()
        return self

    def stop(self) -> dict:
        if self._p:
            self._p.terminate()
            self._p.wait(timeout=5)
        cpu = [s["cpu_pct"] for s in self.samples[1:]]   # first sample has no CPU delta
        mem = [s["mem_mib"] for s in self.samples]
        return {"samples": len(self.samples), "cpu_pct_mean": round(sum(cpu) / len(cpu), 1) if cpu else None,
                "cpu_pct_max": round(max(cpu), 1) if cpu else None,
                "mem_mib_max": round(max(mem), 1) if mem else None}
