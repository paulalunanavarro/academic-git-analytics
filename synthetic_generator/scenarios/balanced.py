import random

from .base import (
    Contributor,
    PlannedCommit,
    balanced_assignments,
    build_contributors,
    build_plan,
    contributor_distribution,
    evenly_spaced_timestamps,
)


def plan_balanced(contributors, commit_count, duration_days, start_date, seed=None):
    random_generator = random.Random(seed)
    assignments = balanced_assignments(
        contributors,
        commit_count,
        random_generator,
    )
    timestamps = evenly_spaced_timestamps(commit_count, duration_days, start_date)
    return build_plan(
        assignments,
        timestamps,
        "balanced",
        duration_days,
        start_date,
        actual_distribution=contributor_distribution(assignments),
    )
