import random

from .base import (
    apportion_assignments,
    build_plan,
    contributor_distribution,
    evenly_spaced_timestamps,
)


def plan_dual_dominant_contributors(
    contributors,
    commit_count,
    duration_days,
    start_date,
    seed=None,
):
    random_generator = random.Random(seed)
    if len(contributors) == 1:
        weights = [1]
    elif len(contributors) == 2:
        weights = [0.50, 0.50]
    else:
        weights = [
            0.40,
            0.40,
            *([0.20 / (len(contributors) - 2)] * (len(contributors) - 2)),
        ]
    assignments = apportion_assignments(
        contributors,
        commit_count,
        weights,
        random_generator,
    )
    timestamps = evenly_spaced_timestamps(commit_count, duration_days, start_date)
    distribution = contributor_distribution(assignments)
    dominant = [contributor.name for contributor in contributors[:2]]
    actual_top_two_share = sum(distribution.get(name, 0) for name in dominant)
    expected_top_two_share = 1 if len(contributors) <= 2 else 0.80
    return build_plan(
        assignments,
        timestamps,
        "dual_dominant_contributors",
        duration_days,
        start_date,
        dominant_contributors=dominant,
        expected_top_two_share=expected_top_two_share,
        actual_top_two_share=actual_top_two_share,
        dominant_distribution={name: distribution.get(name, 0) for name in dominant},
        actual_distribution=distribution,
    )
