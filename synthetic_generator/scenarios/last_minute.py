from datetime import datetime, time, timedelta, timezone
import math
import random

from .base import (
    balanced_assignments,
    build_plan,
    contributor_distribution,
    evenly_spaced_between,
)


def plan_last_minute(
    contributors,
    commit_count,
    duration_days,
    start_date,
    seed=None,
):
    random_generator = random.Random(seed)
    assignments = balanced_assignments(
        contributors,
        commit_count,
        random_generator,
    )

    late_days = max(1, math.ceil(duration_days * 0.20))
    early_days = duration_days - late_days
    late_count = commit_count if early_days == 0 else round(commit_count * 0.80)
    late_count = min(commit_count, max(1, late_count))
    early_count = commit_count - late_count

    timestamps = []
    if early_count:
        early_start = datetime.combine(
            start_date,
            time(hour=9),
            tzinfo=timezone.utc,
        )
        early_end = datetime.combine(
            start_date + timedelta(days=early_days - 1),
            time(hour=17),
            tzinfo=timezone.utc,
        )
        timestamps.extend(evenly_spaced_between(early_start, early_end, early_count))

    late_start_date = start_date + timedelta(days=early_days)
    late_start = datetime.combine(
        late_start_date,
        time(hour=9),
        tzinfo=timezone.utc,
    )
    late_end = datetime.combine(
        start_date + timedelta(days=duration_days - 1),
        time(hour=17),
        tzinfo=timezone.utc,
    )
    timestamps.extend(evenly_spaced_between(late_start, late_end, late_count))

    actual_late_count = sum(
        timestamp.date() >= late_start_date for timestamp in timestamps
    )
    return build_plan(
        assignments,
        timestamps,
        "last_minute",
        duration_days,
        start_date,
        late_window_fraction=late_days / duration_days,
        expected_late_commit_fraction=0.80,
        actual_late_commit_fraction=actual_late_count / commit_count,
        late_window_start=late_start_date.isoformat(),
        actual_distribution=contributor_distribution(assignments),
    )
