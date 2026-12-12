from pathlib import Path

import pytest

from dawri_load.stats import percentile, read_locust_totals
from dawri_load.summary import locust_table, websocket_table

HEADER = (
    "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,"
    "Min Response Time,Max Response Time,Average Content Size,Requests/s,Failures/s,"
    "50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%\n"
)
ROWS = (
    "GET,/api/v1/tickets/[id],900,0,12,15.5,3,80,500,30.0,0.0,12,14,16,18,25,31,40,52,70,80,80\n"
    ",Aggregated,1000,2,13,16.25,3,90,450,33.4,0.07,13,15,17,19,27,34,44,58,80,90,90\n"
)


def test_percentile_nearest_rank() -> None:
    values = [float(n) for n in range(1, 101)]
    assert percentile(values, 50) == 50
    assert percentile(values, 95) == 95
    assert percentile(values, 100) == 100
    assert percentile([7.0], 95) == 7


@pytest.mark.parametrize("pct", [0, 101])
def test_percentile_rejects_bad_pct(pct: float) -> None:
    with pytest.raises(ValueError, match="pct"):
        percentile([1.0], pct)


def test_percentile_needs_values() -> None:
    with pytest.raises(ValueError, match="no values"):
        percentile([], 50)


def test_reads_the_aggregated_locust_row(tmp_path: Path) -> None:
    stats = tmp_path / "locust-500_stats.csv"
    stats.write_text(HEADER + ROWS, encoding="utf-8")
    totals = read_locust_totals(stats)
    assert totals.requests == 1000
    assert totals.failures == 2
    assert totals.rps == 33.4
    assert (totals.p50_ms, totals.p95_ms, totals.p99_ms) == (13, 34, 58)
    assert totals.failure_pct == 0.2


def test_missing_aggregated_row(tmp_path: Path) -> None:
    stats = tmp_path / "locust-1_stats.csv"
    stats.write_text(HEADER, encoding="utf-8")
    with pytest.raises(ValueError, match="Aggregated"):
        read_locust_totals(stats)


def test_summary_tables_sort_by_level(tmp_path: Path) -> None:
    for users in (1000, 100):
        (tmp_path / f"locust-{users}_stats.csv").write_text(HEADER + ROWS, encoding="utf-8")
    (tmp_path / "ws-500.json").write_text(
        '{"connections_requested": 500, "connections_open_at_end": 500, "samples": 9980,'
        ' "missed": 0, "p50_ms": 21.0, "p95_ms": 48.2, "p99_ms": 60.1, "max_ms": 90.0}',
        encoding="utf-8",
    )
    table = locust_table(tmp_path).splitlines()
    assert table[2].startswith("| 100 |")
    assert table[3].startswith("| 1000 |")
    assert "| 33.4 | 13 | 34 | 58 | 2 (0.20%) |" in table[2]
    assert "| 500 | 500 | 9980 | 0 | 21.0 | 48.2 | 60.1 | 90.0 |" in websocket_table(tmp_path)
