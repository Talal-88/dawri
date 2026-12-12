"""Scenarios: one branch, its services and how customers really behave there.

Each service has the minutes per customer the admin typed in (`default_min`, what the naive
model uses) and the real average (`true_min`), which customers follow but nobody knows. Service
times are log-normal, a common model for service times: always positive, with a long right tail
of slow customers.
"""

from dataclasses import dataclass, field, replace

# Customers arriving per hour, relative to the peak, for each opening hour (08:00 to 16:00):
# a morning rush, a quieter lunch and a second peak in the afternoon.
DEFAULT_PROFILE = (0.55, 1.0, 0.95, 0.75, 0.6, 0.8, 0.9, 0.5)


@dataclass(frozen=True)
class ServiceSpec:
    prefix: str
    default_min: float
    true_min: float
    counters: int
    peak_per_hour: float
    cv: float = 0.6  # standard deviation / mean of the service time
    # From this day on (0-based) the real average changes to `drift_to_min`, for example when
    # a new, slower employee takes over. None keeps it constant.
    drift_day: int | None = None
    drift_to_min: float | None = None

    def true_min_on(self, day: int) -> float:
        if self.drift_day is not None and self.drift_to_min is not None and day >= self.drift_day:
            return self.drift_to_min
        return self.true_min


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    services: tuple[ServiceSpec, ...]
    profile: tuple[float, ...] = DEFAULT_PROFILE
    open_minute: int = 8 * 60
    no_show_rate: float = 0.05
    # Minutes a counter waits for a customer who does not come before calling the next one.
    no_show_wait_min: float = 2.0
    tags: tuple[str, ...] = field(default=())

    @property
    def close_minute(self) -> int:
        return self.open_minute + 60 * len(self.profile)


# The demo branch's services and defaults (backend/app/services/seed.py: A 5, B 8, C 12 min).
# The real averages differ from the defaults, as they do when an admin guesses.
WRONG_DEFAULTS = Scenario(
    name="wrong-defaults",
    description="Admin defaults differ from the real averages (A too low, B too high, C too low)",
    services=(
        ServiceSpec("A", default_min=5.0, true_min=7.0, counters=2, peak_per_hour=14.0),
        ServiceSpec("B", default_min=8.0, true_min=6.0, counters=1, peak_per_hour=8.0),
        ServiceSpec("C", default_min=12.0, true_min=15.0, counters=2, peak_per_hour=6.5),
    ),
)

# Control: the admin guessed every average exactly. Learning cannot help much here.
RIGHT_DEFAULTS = replace(
    WRONG_DEFAULTS,
    name="right-defaults",
    description="Control: every admin default equals the real average",
    services=tuple(replace(s, default_min=s.true_min) for s in WRONG_DEFAULTS.services),
)

# The defaults start right, then service A slows down from 6 to 9 minutes on day 10.
DRIFT = Scenario(
    name="drift",
    description="Defaults start right; from day 10 service A slows from 6 to 9 minutes",
    services=(
        ServiceSpec(
            "A",
            default_min=6.0,
            true_min=6.0,
            counters=2,
            peak_per_hour=13.0,
            drift_day=10,
            drift_to_min=9.0,
        ),
        ServiceSpec("B", default_min=6.0, true_min=6.0, counters=1, peak_per_hour=8.0),
        ServiceSpec("C", default_min=15.0, true_min=15.0, counters=2, peak_per_hour=6.5),
    ),
)

SCENARIOS = {s.name: s for s in (WRONG_DEFAULTS, RIGHT_DEFAULTS, DRIFT)}
