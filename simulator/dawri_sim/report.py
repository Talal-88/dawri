"""Accuracy of the two estimates: mean absolute error, bias and the improvement."""

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass

from dawri_sim.engine import Customer, simulate
from dawri_sim.scenarios import Scenario


@dataclass(frozen=True)
class Accuracy:
    customers: int
    mean_actual_wait: float
    naive_mae: float
    smart_mae: float
    naive_bias: float  # mean of predicted - actual: below 0 means the model promises too little
    smart_bias: float
    naive_p90: float  # 90th percentile of the absolute error
    smart_p90: float

    @property
    def improvement_pct(self) -> float:
        """How much smaller the smart model's mean absolute error is, in percent."""
        if self.naive_mae == 0:
            return 0.0
        return 100 * (self.naive_mae - self.smart_mae) / self.naive_mae

    def as_dict(self) -> dict[str, float]:
        return {**asdict(self), "improvement_pct": self.improvement_pct}


def p90(values: Sequence[float]) -> float:
    ordered = sorted(values)
    return ordered[max(math.ceil(0.9 * len(ordered)) - 1, 0)]


def accuracy(customers: Iterable[Customer]) -> Accuracy:
    rows = list(customers)
    if not rows:
        raise ValueError("No customers to measure.")
    naive_err = [c.naive_min - c.actual_wait for c in rows]
    smart_err = [c.smart_min - c.actual_wait for c in rows]
    return Accuracy(
        customers=len(rows),
        mean_actual_wait=statistics.fmean(c.actual_wait for c in rows),
        naive_mae=statistics.fmean(abs(e) for e in naive_err),
        smart_mae=statistics.fmean(abs(e) for e in smart_err),
        naive_bias=statistics.fmean(naive_err),
        smart_bias=statistics.fmean(smart_err),
        naive_p90=p90([abs(e) for e in naive_err]),
        smart_p90=p90([abs(e) for e in smart_err]),
    )


@dataclass(frozen=True)
class ScenarioResult:
    scenario: Scenario
    days: int
    seed: int
    overall: Accuracy
    by_service: dict[str, Accuracy]
    # Improvement of each repeat run with seeds seed, seed + 1, ...
    repeat_improvements: list[float]


def run_scenario(scenario: Scenario, days: int, seed: int, repeats: int) -> ScenarioResult:
    customers = simulate(scenario, days, seed)
    by_service = {
        spec.prefix: accuracy(c for c in customers if c.service == spec.prefix)
        for spec in scenario.services
    }
    repeat_improvements = [
        accuracy(simulate(scenario, days, seed + n)).improvement_pct for n in range(repeats)
    ]
    return ScenarioResult(
        scenario, days, seed, accuracy(customers), by_service, repeat_improvements
    )


def to_markdown(results: Sequence[ScenarioResult]) -> str:
    lines = [
        "| Scenario | Customers | Mean wait (min) | MAE naive (min) | MAE smart (min) "
        "| Improvement | Bias naive | Bias smart | Improvement range over seeds |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        a = r.overall
        low, high = min(r.repeat_improvements), max(r.repeat_improvements)
        lines.append(
            f"| {r.scenario.name} | {a.customers} | {a.mean_actual_wait:.1f} | {a.naive_mae:.2f} "
            f"| {a.smart_mae:.2f} | {a.improvement_pct:.1f}% | {a.naive_bias:+.2f} "
            f"| {a.smart_bias:+.2f} | {low:.1f}% to {high:.1f}% ({len(r.repeat_improvements)}) |"
        )
    lines += ["", "| Scenario | Service | Customers | MAE naive | MAE smart | Improvement |"]
    lines.append("|---|---|---|---|---|---|")
    for r in results:
        for prefix, a in r.by_service.items():
            lines.append(
                f"| {r.scenario.name} | {prefix} | {a.customers} | {a.naive_mae:.2f} "
                f"| {a.smart_mae:.2f} | {a.improvement_pct:.1f}% |"
            )
    return "\n".join(lines)


def to_json(results: Sequence[ScenarioResult]) -> list[dict[str, object]]:
    return [
        {
            "scenario": r.scenario.name,
            "description": r.scenario.description,
            "days": r.days,
            "seed": r.seed,
            "overall": r.overall.as_dict(),
            "by_service": {k: v.as_dict() for k, v in r.by_service.items()},
            "repeat_improvements": r.repeat_improvements,
        }
        for r in results
    ]
