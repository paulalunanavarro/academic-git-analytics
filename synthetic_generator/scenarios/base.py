from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import math
import re


@dataclass(frozen=True)
class Contributor:
    name: str
    email: str
    synthetic_student_id: str | None = None


@dataclass(frozen=True)
class PlannedCommit:
    contributor: Contributor
    committed_at: datetime


@dataclass(frozen=True)
class ScenarioPlan(Sequence):
    commits: tuple[PlannedCommit, ...]
    ground_truth: dict[str, object]

    def __getitem__(self, index):
        return self.commits[index]

    def __len__(self):
        return len(self.commits)


def build_contributors(count, repository_name="synthetic"):
    repository_identity = repository_name.casefold()
    repository_email_slug = normalize_repository_identity_slug(repository_name)
    return tuple(
        Contributor(
            name=f"Student {index}",
            email=f"student{index}.{repository_email_slug}@example.test",
            synthetic_student_id=f"SYN-{repository_identity}-{index:02d}",
        )
        for index in range(1, count + 1)
    )


def normalize_repository_identity_slug(repository_name):
    normalized_name = repository_name.casefold()
    if not normalized_name:
        raise ValueError(
            "Repository name must contain at least one ASCII letter or number."
        )
    if (
        len(normalized_name) <= 40
        and re.fullmatch(r"[a-z0-9_-]+(?:\.[a-z0-9_-]+)*", normalized_name)
    ):
        return normalized_name

    readable_prefix = re.sub(r"[^a-z0-9_-]+", "-", normalized_name).strip("-")
    digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()[:10]
    return f"{readable_prefix[:29].rstrip('-')}-{digest}"


def apportion_assignments(contributors, commit_count, weights, random_generator):
    total_weight = sum(weights)
    raw_counts = [commit_count * weight / total_weight for weight in weights]
    counts = [math.floor(value) for value in raw_counts]
    remaining = commit_count - sum(counts)
    remainder_order = sorted(
        range(len(contributors)),
        key=lambda index: (-(raw_counts[index] - counts[index]), index),
    )
    for index in remainder_order[:remaining]:
        counts[index] += 1

    assignments = [
        contributor
        for contributor, count in zip(contributors, counts, strict=True)
        for _ in range(count)
    ]
    random_generator.shuffle(assignments)
    return assignments


def balanced_assignments(contributors, commit_count, random_generator):
    return apportion_assignments(
        contributors,
        commit_count,
        [1] * len(contributors),
        random_generator,
    )


def evenly_spaced_timestamps(commit_count, duration_days, start_date):
    start = datetime.combine(start_date, time(hour=9), tzinfo=timezone.utc)
    end = datetime.combine(
        start_date + timedelta(days=duration_days - 1),
        time(hour=17),
        tzinfo=timezone.utc,
    )
    return evenly_spaced_between(start, end, commit_count)


def evenly_spaced_between(start, end, count):
    if count == 0:
        return []
    if count == 1:
        return [start]
    available_seconds = (end - start).total_seconds()
    return [
        start + timedelta(seconds=round(available_seconds * index / (count - 1)))
        for index in range(count)
    ]


def timestamps_for_day_indexes(start_date, day_indexes):
    occurrences = Counter(day_indexes)
    positions = Counter()
    timestamps = []
    for day_index in sorted(day_indexes):
        count = occurrences[day_index]
        position = positions[day_index]
        positions[day_index] += 1
        if count == 1:
            seconds_after_midnight = 13 * 60 * 60
        else:
            seconds_after_midnight = 9 * 60 * 60 + round(
                8 * 60 * 60 * position / (count - 1)
            )
        timestamps.append(
            datetime.combine(
                start_date + timedelta(days=day_index),
                time(),
                tzinfo=timezone.utc,
            )
            + timedelta(seconds=seconds_after_midnight)
        )
    return timestamps


def build_plan(
    assignments,
    timestamps,
    behavior,
    duration_days,
    start_date,
    **ground_truth,
):
    commits = tuple(
        PlannedCommit(contributor=contributor, committed_at=committed_at)
        for contributor, committed_at in zip(assignments, timestamps, strict=True)
    )
    common = activity_ground_truth(commits, duration_days, start_date)
    common.update(ground_truth)
    return ScenarioPlan(
        commits=commits,
        ground_truth={"behavior": behavior, **common},
    )


def contributor_distribution(assignments):
    counts = Counter(contributor.name for contributor in assignments)
    total = len(assignments)
    return {
        name: count / total if total else 0
        for name, count in sorted(counts.items())
    }


def activity_ground_truth(commits, duration_days, start_date):
    active_indexes = sorted(
        {
            (commit.committed_at.date() - start_date).days
            for commit in commits
        }
    )
    if not active_indexes:
        return {
            "active_days": 0,
            "active_day_ratio": 0,
            "max_inactive_gap_days": duration_days,
            "burst_count": 0,
        }

    gaps = [active_indexes[0], duration_days - 1 - active_indexes[-1]]
    gaps.extend(
        current - previous - 1
        for previous, current in zip(active_indexes, active_indexes[1:])
    )
    burst_count = 1 + sum(
        current > previous + 1
        for previous, current in zip(active_indexes, active_indexes[1:])
    )
    return {
        "active_days": len(active_indexes),
        "active_day_ratio": len(active_indexes) / duration_days,
        "max_inactive_gap_days": max(gaps, default=0),
        "burst_count": burst_count,
    }
