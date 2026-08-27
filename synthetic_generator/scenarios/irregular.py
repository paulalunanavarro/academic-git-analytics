import random

from .base import (
    balanced_assignments,
    build_plan,
    contributor_distribution,
    timestamps_for_day_indexes,
)


def plan_irregular(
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
    blocks = _activity_blocks(duration_days, random_generator)
    day_indexes = _assign_days_to_blocks(commit_count, blocks, random_generator)
    timestamps = timestamps_for_day_indexes(start_date, day_indexes)
    return build_plan(
        assignments,
        timestamps,
        "irregular",
        duration_days,
        start_date,
        planned_burst_count=len(blocks),
        actual_distribution=contributor_distribution(assignments),
    )


def _activity_blocks(duration_days, random_generator):
    if duration_days < 7:
        return [list(range(duration_days))]
    if duration_days < 12:
        return [[0], [duration_days // 2], [duration_days - 1]]
    burst_count = min(4, max(3, duration_days // 4))
    if duration_days >= 24:
        burst_count = random_generator.choice((3, 4))

    blocks = []
    for index in range(burst_count):
        segment_start = round(index * duration_days / burst_count)
        segment_end = round((index + 1) * duration_days / burst_count) - 1
        segment_length = max(1, segment_end - segment_start + 1)
        maximum_length = max(1, segment_length - 2)
        block_length = min(maximum_length, random_generator.randint(2, 3))
        earliest = segment_start + (1 if index else 0)
        latest = segment_end - block_length + 1 - (
            1 if index < burst_count - 1 else 0
        )
        start = earliest if latest <= earliest else random_generator.randint(earliest, latest)
        blocks.append(list(range(start, start + block_length)))
    return blocks


def _assign_days_to_blocks(commit_count, blocks, random_generator):
    selected = []
    if commit_count >= len(blocks):
        selected.extend(random_generator.choice(block) for block in blocks)
    else:
        selected.extend(random_generator.choice(block) for block in blocks[:commit_count])

    candidates = [day for block in blocks for day in block]
    while len(selected) < commit_count:
        selected.append(candidates[(len(selected) - len(blocks)) % len(candidates)])
    random_generator.shuffle(selected)
    return sorted(selected)
