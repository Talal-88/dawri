"""Waiting time estimate.

people ahead x minutes per customer, shared between the counters serving the service.

Minutes per customer come from the service's recent real service times (served_at to
finished_at of the last RECENT_SAMPLES served tickets in RECENT_DAYS days), blended with the
default the admin set. The default counts as PRIOR_WEIGHT extra customers, so a new service
starts at its default and moves towards the measured time as customers are served, and one very
slow or very fast customer cannot swing the estimate.
"""

import math

RECENT_SAMPLES = 20
RECENT_DAYS = 14
PRIOR_WEIGHT = 5
# One sample longer than this is cut down (for example a ticket nobody marked as complete).
MAX_SAMPLE_MINUTES = 60.0


def blended_minutes(
    default_minutes: float, recent_total: float, recent_count: int, prior_weight: int = PRIOR_WEIGHT
) -> float:
    """Average of the recent samples and the default, the default weighted as prior_weight."""
    return (recent_total + prior_weight * default_minutes) / (recent_count + prior_weight)


def estimate_wait_minutes(
    people_ahead: int, minutes_per_customer: float, open_counters: int
) -> int:
    if people_ahead <= 0:
        return 0
    counters = max(open_counters, 1)
    return math.ceil(people_ahead * minutes_per_customer / counters)
