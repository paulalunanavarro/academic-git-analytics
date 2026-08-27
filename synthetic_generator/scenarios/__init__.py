from .balanced import plan_balanced
from .base import Contributor, PlannedCommit, ScenarioPlan, build_contributors
from .dominant_contributor import plan_dominant_contributor
from .dual_dominant_contributors import plan_dual_dominant_contributors
from .irregular import plan_irregular
from .last_minute import plan_last_minute
from .low_activity import plan_low_activity


_SCENARIOS = {
    "balanced": plan_balanced,
    "dominant_contributor": plan_dominant_contributor,
    "dual_dominant_contributors": plan_dual_dominant_contributors,
    "irregular": plan_irregular,
    "last_minute": plan_last_minute,
    "low_activity": plan_low_activity,
}


def available_scenarios():
    return tuple(sorted(_SCENARIOS))


def get_scenario(name):
    try:
        return _SCENARIOS[name]
    except KeyError as exc:
        allowed = ", ".join(available_scenarios())
        raise ValueError(f"Unknown scenario: {name}. Available scenarios: {allowed}") from exc

__all__ = [
    "Contributor",
    "PlannedCommit",
    "ScenarioPlan",
    "available_scenarios",
    "build_contributors",
    "get_scenario",
    "plan_balanced",
]
