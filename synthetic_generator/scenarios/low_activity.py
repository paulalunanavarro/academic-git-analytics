import random

from .base import (
    balanced_assignments,
    build_plan,
    contributor_distribution,
    timestamps_for_day_indexes,
)


def plan_low_activity(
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
    active_day_count = min(
        commit_count,
        duration_days,
        max(1, round(duration_days * 0.12)),
    )
    active_days = _sparse_active_days(
        duration_days,
        active_day_count,
        random_generator,
    )
    selected_days = [
        active_days[index % len(active_days)] for index in range(commit_count)
    ]
    random_generator.shuffle(selected_days)
    timestamps = timestamps_for_day_indexes(start_date, sorted(selected_days))
    return build_plan(
        assignments,
        timestamps,
        "low_activity",
        duration_days,
        start_date,
        target_active_day_ratio=0.12,
        actual_distribution=contributor_distribution(assignments),
    )


def _sparse_active_days(duration_days, active_day_count, random_generator):
    if active_day_count == 1:
        return [random_generator.randrange(duration_days)]

    spacing = (duration_days - 1) / (active_day_count - 1)
    days = [0]
    for index in range(1, active_day_count - 1):
        base = round(index * spacing)
        jitter_limit = max(0, int(spacing // 4))
        jitter = random_generator.randint(-jitter_limit, jitter_limit)
        minimum = days[-1] + 1
        maximum = duration_days - (active_day_count - index)
        days.append(min(maximum, max(minimum, base + jitter)))
    days.append(duration_days - 1)
    return days
