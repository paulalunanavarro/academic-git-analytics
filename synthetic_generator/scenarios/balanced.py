from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
import random


@dataclass(frozen=True)
class Contributor:
    name: str
    email: str


@dataclass(frozen=True)
class PlannedCommit:
    contributor: Contributor
    committed_at: datetime


def build_contributors(count):
    return tuple(
        Contributor(
            name=f"Student {index}",
            email=f"student{index}@example.test",
        )
        for index in range(1, count + 1)
    )


def plan_balanced(contributors, commit_count, duration_days, start_date, seed=None):
    random_generator = random.Random(seed)
    assigned_contributors = [
        contributors[index % len(contributors)] for index in range(commit_count)
    ]
    random_generator.shuffle(assigned_contributors)

    start = datetime.combine(start_date, time(hour=9), tzinfo=timezone.utc)
    available_seconds = ((duration_days - 1) * 24 + 8) * 60 * 60
    if commit_count == 1:
        timestamps = [start]
    else:
        timestamps = [
            start
            + timedelta(seconds=round(available_seconds * index / (commit_count - 1)))
            for index in range(commit_count)
        ]

    return tuple(
        PlannedCommit(contributor=contributor, committed_at=committed_at)
        for contributor, committed_at in zip(
            assigned_contributors, timestamps, strict=True
        )
    )
