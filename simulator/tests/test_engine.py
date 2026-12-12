import random
import statistics
from dataclasses import replace

import pytest

from dawri_sim.backend import eta
from dawri_sim.engine import MINUTES_PER_DAY, Customer, History, service_minutes, simulate
from dawri_sim.scenarios import DRIFT, SCENARIOS, WRONG_DEFAULTS, Scenario, ServiceSpec


def test_uses_the_backend_estimate() -> None:
    # The simulator must measure the code that ships, not a copy.
    assert eta.__file__ is not None
    assert eta.__file__.replace("\\", "/").endswith("backend/app/services/eta.py")


def test_the_same_seed_gives_the_same_days() -> None:
    assert simulate(WRONG_DEFAULTS, days=3, seed=7) == simulate(WRONG_DEFAULTS, days=3, seed=7)
    assert simulate(WRONG_DEFAULTS, days=3, seed=7) != simulate(WRONG_DEFAULTS, days=3, seed=8)


def test_service_times_have_the_requested_mean() -> None:
    rng = random.Random(1)
    samples = [service_minutes(7.0, 0.6, rng) for _ in range(50_000)]
    assert statistics.fmean(samples) == pytest.approx(7.0, rel=0.02)
    assert min(samples) > 0


class TestHistory:
    def test_only_services_finished_before_now_count(self) -> None:
        history = History()
        history.add(10.0, 4.0)
        history.add(30.0, 8.0)
        assert history.recent(20.0) == (4.0, 1)
        assert history.recent(30.0) == (12.0, 2)

    def test_keeps_the_latest_samples_only(self) -> None:
        history = History()
        for n in range(eta.RECENT_SAMPLES + 5):
            history.add(float(n), float(n))
        total, count = history.recent(1_000.0)
        assert count == eta.RECENT_SAMPLES
        assert total == sum(range(5, eta.RECENT_SAMPLES + 5))

    def test_forgets_old_days_and_caps_long_services(self) -> None:
        history = History()
        history.add(0.0, 5.0)
        history.add(eta.RECENT_DAYS * MINUTES_PER_DAY + 10.0, 500.0)
        now = eta.RECENT_DAYS * MINUTES_PER_DAY + 20.0
        assert history.recent(now) == (eta.MAX_SAMPLE_MINUTES, 1)


@pytest.fixture(scope="module")
def customers() -> list[Customer]:
    return simulate(WRONG_DEFAULTS, days=5, seed=11)


class TestQueue:
    def test_nobody_is_called_before_joining(self, customers: list[Customer]) -> None:
        assert all(c.called >= c.joined for c in customers)

    def test_first_come_first_served(self, customers: list[Customer]) -> None:
        for spec in WRONG_DEFAULTS.services:
            for day in range(5):
                line = [c for c in customers if c.service == spec.prefix and c.day == day]
                assert [c.called for c in line] == sorted(c.called for c in line)
                assert [c.joined for c in line] == sorted(c.joined for c in line)

    def test_no_more_customers_at_counters_than_counters(
        self,
        customers: list[Customer],
    ) -> None:
        for spec in WRONG_DEFAULTS.services:
            served = [c for c in customers if c.service == spec.prefix and c.showed]
            for c in served:
                busy = sum(1 for o in served if o.called <= c.called < o.called + o.service_min)
                assert busy <= spec.counters

    def test_joining_closes_at_closing_time(self, customers: list[Customer]) -> None:
        for c in customers:
            minute = c.joined - c.day * MINUTES_PER_DAY
            assert WRONG_DEFAULTS.open_minute <= minute < WRONG_DEFAULTS.close_minute

    def test_naive_uses_the_admin_default(self, customers: list[Customer]) -> None:
        specs = {s.prefix: s for s in WRONG_DEFAULTS.services}
        for c in customers:
            spec = specs[c.service]
            expected = eta.estimate_wait_minutes(c.people_ahead, spec.default_min, spec.counters)
            assert c.naive_min == expected

    def test_both_models_agree_before_anyone_was_served(
        self,
        customers: list[Customer],
    ) -> None:
        first = [c for c in customers if c.day == 0][:3]
        assert all(c.smart_min == c.naive_min for c in first)


def test_smart_model_learns_a_badly_wrong_default() -> None:
    from dawri_sim.report import accuracy

    scenario = Scenario(
        name="very-wrong",
        description="test",
        services=(ServiceSpec("A", default_min=2.0, true_min=10.0, counters=2, peak_per_hour=11),),
    )
    result = accuracy(simulate(scenario, days=10, seed=3))
    assert result.smart_mae < result.naive_mae / 2


def test_drift_changes_the_real_average() -> None:
    spec = DRIFT.services[0]
    assert spec.drift_day == 10
    assert spec.true_min_on(9) == spec.true_min == 6.0
    assert spec.true_min_on(10) == spec.drift_to_min == 9.0
    assert replace(spec, drift_day=None).true_min_on(99) == spec.true_min


def test_every_scenario_is_stable_and_runs() -> None:
    for scenario in SCENARIOS.values():
        for spec in scenario.services:
            # Busiest hour still below the counters' capacity on average over the day.
            mean_rate = spec.peak_per_hour * statistics.fmean(scenario.profile)
            capacity = spec.counters * 60 / max(spec.true_min, spec.drift_to_min or 0)
            assert mean_rate < capacity, (scenario.name, spec.prefix)
        assert simulate(scenario, days=1, seed=1)
