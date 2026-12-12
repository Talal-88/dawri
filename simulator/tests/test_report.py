import json
from pathlib import Path

import pytest

from dawri_sim.__main__ import main
from dawri_sim.engine import Customer
from dawri_sim.report import accuracy, p90, run_scenario, to_markdown
from dawri_sim.scenarios import WRONG_DEFAULTS


def customer(actual: float, naive: int, smart: int) -> Customer:
    return Customer(
        service="A",
        day=0,
        joined=0.0,
        called=actual,
        service_min=5.0,
        showed=True,
        people_ahead=1,
        naive_min=naive,
        smart_min=smart,
    )


def test_accuracy_numbers() -> None:
    result = accuracy([customer(10, 6, 9), customer(4, 6, 5)])
    assert result.customers == 2
    assert result.mean_actual_wait == 7
    assert result.naive_mae == 3  # |6-10| and |6-4|
    assert result.smart_mae == 1
    assert result.naive_bias == -1  # (-4 + 2) / 2
    assert result.smart_bias == 0
    assert result.improvement_pct == pytest.approx(66.67, abs=0.01)


def test_accuracy_needs_customers() -> None:
    with pytest.raises(ValueError, match="No customers"):
        accuracy([])


def test_p90() -> None:
    assert p90([float(n) for n in range(1, 11)]) == 9
    assert p90([5.0]) == 5


def test_run_scenario_and_markdown() -> None:
    result = run_scenario(WRONG_DEFAULTS, days=2, seed=5, repeats=2)
    assert set(result.by_service) == {"A", "B", "C"}
    assert len(result.repeat_improvements) == 2
    assert sum(a.customers for a in result.by_service.values()) == result.overall.customers
    table = to_markdown([result])
    assert "| wrong-defaults |" in table


def test_cli_writes_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "results.json"
    main(["--scenario", "drift", "--days", "2", "--repeats", "1", "--json", str(out)])
    assert "| drift |" in capsys.readouterr().out
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data[0]["scenario"] == "drift"
    assert "improvement_pct" in data[0]["overall"]
