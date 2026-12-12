"""Small statistics and result-file helpers shared by the probe and the summary."""

import csv
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


def percentile(values: Sequence[float], pct: float) -> float:
    """Nearest-rank percentile (the smallest value with at least pct% of values at or below)."""
    if not values:
        raise ValueError("percentile of no values")
    if not 0 < pct <= 100:
        raise ValueError("pct must be in (0, 100]")
    ordered = sorted(values)
    return ordered[max(math.ceil(pct / 100 * len(ordered)) - 1, 0)]


@dataclass(frozen=True)
class LocustTotals:
    requests: int
    failures: int
    rps: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    avg_ms: float

    @property
    def failure_pct(self) -> float:
        return 100 * self.failures / self.requests if self.requests else 0.0


def read_locust_totals(stats_csv: Path) -> LocustTotals:
    """The "Aggregated" row of a Locust *_stats.csv file (all requests together)."""
    with stats_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["Name"] == "Aggregated":
                return LocustTotals(
                    requests=int(row["Request Count"]),
                    failures=int(row["Failure Count"]),
                    rps=float(row["Requests/s"]),
                    p50_ms=float(row["50%"]),
                    p95_ms=float(row["95%"]),
                    p99_ms=float(row["99%"]),
                    avg_ms=float(row["Average Response Time"]),
                )
    raise ValueError(f"No Aggregated row in {stats_csv}")
