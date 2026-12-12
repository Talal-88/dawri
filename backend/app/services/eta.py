"""Waiting time estimate.

Naive model for now: people ahead x the service's default minutes per customer, shared between
the counters currently serving that service. Phase 8 replaces the per-customer minutes with a
recent average.
"""

import math


def estimate_wait_minutes(
    people_ahead: int, minutes_per_customer: float, open_counters: int
) -> int:
    if people_ahead <= 0:
        return 0
    counters = max(open_counters, 1)
    return math.ceil(people_ahead * minutes_per_customer / counters)
