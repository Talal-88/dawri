"""Discrete-event simulation of one branch over several days.

Each service has its own counters and a first-come, first-served line (M/G/c). When a customer
joins, both models predict the wait with the same formula Dawri uses
(people ahead x minutes per customer / open counters); they differ only in the minutes:

- naive: the admin's fixed default (Dawri up to v0.7.0)
- smart: the default blended with the latest real service times (Dawri from v0.8.0)

The actual wait is the time from joining to being called. Times are in minutes; absolute time
is day * 1440 + minute of the day.
"""

import bisect
import heapq
import math
import random
from dataclasses import dataclass

from dawri_sim.backend import eta
from dawri_sim.scenarios import Scenario, ServiceSpec

MINUTES_PER_DAY = 1440


@dataclass(frozen=True)
class Customer:
    service: str
    day: int
    joined: float  # absolute minutes
    called: float  # absolute minutes
    service_min: float  # 0 for a no-show
    showed: bool
    people_ahead: int
    naive_min: int
    smart_min: int

    @property
    def actual_wait(self) -> float:
        return self.called - self.joined


def arrival_times(scenario: Scenario, spec: ServiceSpec, rng: random.Random) -> list[float]:
    """Minutes of the day customers arrive: a Poisson process whose rate changes every hour."""
    times: list[float] = []
    for hour, factor in enumerate(scenario.profile):
        rate = spec.peak_per_hour * factor / 60  # customers per minute
        start = scenario.open_minute + 60 * hour
        t = start + rng.expovariate(rate)
        while t < start + 60:
            times.append(t)
            t += rng.expovariate(rate)
    return times


def service_minutes(mean: float, cv: float, rng: random.Random) -> float:
    """A log-normal service time with the given mean and coefficient of variation."""
    sigma2 = math.log(1 + cv * cv)
    return rng.lognormvariate(math.log(mean) - sigma2 / 2, math.sqrt(sigma2))


class History:
    """Finished services of one service, as backend.repositories.tickets.recent_service_minutes
    sees them: the latest eta.RECENT_SAMPLES in eta.RECENT_DAYS, each capped."""

    def __init__(self) -> None:
        self._finished: list[float] = []  # sorted finish times
        self._minutes: list[float] = []

    def add(self, finished: float, minutes: float) -> None:
        index = bisect.bisect_right(self._finished, finished)
        self._finished.insert(index, finished)
        self._minutes.insert(index, minutes)

    def recent(self, now: float) -> tuple[float, int]:
        end = bisect.bisect_right(self._finished, now)
        since = now - eta.RECENT_DAYS * MINUTES_PER_DAY
        start = max(bisect.bisect_left(self._finished, since), end - eta.RECENT_SAMPLES)
        samples = [min(m, eta.MAX_SAMPLE_MINUTES) for m in self._minutes[start:end]]
        return sum(samples), len(samples)


def simulate_day(
    scenario: Scenario,
    spec: ServiceSpec,
    day: int,
    history: History,
    rng: random.Random,
) -> list[Customer]:
    """One day of one service. Joining closes at closing time; the line is then served out."""
    offset = day * MINUTES_PER_DAY
    joins = [offset + t for t in arrival_times(scenario, spec, rng)]
    mean = spec.true_min_on(day)

    # FIFO with c counters: each customer goes to the counter that is free first.
    free_at = [float(offset + scenario.open_minute)] * spec.counters
    heapq.heapify(free_at)
    schedule: list[tuple[float, float, bool]] = []  # (called, service minutes, showed)
    for joined in joins:
        called = max(joined, heapq.heappop(free_at))
        showed = rng.random() >= scenario.no_show_rate
        minutes = service_minutes(mean, spec.cv, rng) if showed else 0.0
        busy = minutes if showed else scenario.no_show_wait_min
        heapq.heappush(free_at, called + busy)
        schedule.append((called, minutes, showed))

    # Every service of the day goes into the history now; History.recent only counts the ones
    # that had finished by the moment it is asked, so the smart model never sees the future.
    for called, minutes, showed in schedule:
        if showed:
            history.add(called + minutes, minutes)

    customers: list[Customer] = []
    for index, joined in enumerate(joins):
        # People still waiting (not yet called) when this customer joins.
        people_ahead = sum(1 for called, _, _ in schedule[:index] if called > joined)
        total, count = history.recent(joined)
        smart = eta.blended_minutes(spec.default_min, total, count)
        called, minutes, showed = schedule[index]
        customers.append(
            Customer(
                service=spec.prefix,
                day=day,
                joined=joined,
                called=called,
                service_min=minutes,
                showed=showed,
                people_ahead=people_ahead,
                naive_min=eta.estimate_wait_minutes(people_ahead, spec.default_min, spec.counters),
                smart_min=eta.estimate_wait_minutes(people_ahead, smart, spec.counters),
            )
        )
    return customers


def simulate(scenario: Scenario, days: int, seed: int) -> list[Customer]:
    """All customers of `days` simulated days. The same seed always gives the same result."""
    rng = random.Random(seed)
    histories = {spec.prefix: History() for spec in scenario.services}
    customers: list[Customer] = []
    for day in range(days):
        for spec in scenario.services:
            customers.extend(simulate_day(scenario, spec, day, histories[spec.prefix], rng))
    return customers
