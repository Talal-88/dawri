"""Markdown tables from a results folder (Locust CSV files and probe JSON files).

uv run python -m dawri_load.summary results
"""

import json
import re
import sys
from pathlib import Path

from dawri_load.stats import read_locust_totals


def _level(path: Path) -> int:
    match = re.search(r"-(\d+)", path.name)
    return int(match.group(1)) if match else 0


def locust_table(results: Path) -> str:
    files = sorted(results.glob("locust-*_stats.csv"), key=_level)
    lines = [
        "| Users | Requests | Requests/s | p50 (ms) | p95 (ms) | p99 (ms) | Failures |",
        "|---|---|---|---|---|---|---|",
    ]
    for path in files:
        t = read_locust_totals(path)
        lines.append(
            f"| {_level(path)} | {t.requests} | {t.rps:.1f} | {t.p50_ms:.0f} | {t.p95_ms:.0f} "
            f"| {t.p99_ms:.0f} | {t.failures} ({t.failure_pct:.2f}%) |"
        )
    return "\n".join(lines)


def websocket_table(results: Path) -> str:
    files = sorted(results.glob("ws-*.json"), key=_level)
    lines = [
        "| Connections | Open at end | Samples | Missed | p50 (ms) | p95 (ms) | p99 (ms) "
        "| Max (ms) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for path in files:
        r = json.loads(path.read_text(encoding="utf-8"))
        lines.append(
            f"| {r['connections_requested']} | {r['connections_open_at_end']} | {r['samples']} "
            f"| {r['missed']} | {r['p50_ms']} | {r['p95_ms']} | {r['p99_ms']} | {r['max_ms']} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    results = Path(args[0] if args else "results")
    print("### API load test (Locust)\n")
    print(locust_table(results))
    print("\n### Real-time latency (call next to ticket update)\n")
    print(websocket_table(results))


if __name__ == "__main__":
    main()
