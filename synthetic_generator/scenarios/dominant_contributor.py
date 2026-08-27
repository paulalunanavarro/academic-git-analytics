import random

from .base import (
    apportion_assignments,
    build_plan,
    contributor_distribution,
    evenly_spaced_timestamps,
)


def plan_dominant_contributor(
    contributors,
    commit_count,
    duration_days,
    start_date,
    seed=None,
):
    random_generator = random.Random(seed)
    if len(contributors) == 1:
        weights = [1]
    else:
        weights = [0.70, *([0.30 / (len(contributors) - 1)] * (len(contributors) - 1))]
    assignments = apportion_assignments(
        contributors,
        commit_count,
        weights,
        random_generator,
    )
    timestamps = evenly_spaced_timestamps(commit_count, duration_days, start_date)
    distribution = contributor_distribution(assignments)
    dominant = contributors[0].name
    return build_plan(
        assignments,
        timestamps,
        "dominant_contributor",
        duration_days,
        start_date,
        dominant_contributor=dominant,
        expected_dominant_share=1 if len(contributors) == 1 else 0.70,
        actual_dominant_share=distribution.get(dominant, 0),
        dominant_distribution=distribution,
    )
