from collections import Counter
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import random
import re
import shutil
import tempfile

from .git_manager import GitCommandError, GitManager
from .scenarios import available_scenarios, build_contributors, get_scenario
from .templates import available_templates, get_template


PACKAGE_ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT_ROOT = PACKAGE_ROOT / "output"
VALID_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
WORK_TYPES = ("assignment", "project", "exam")
COLLABORATION_MODES = ("individual", "group")
GROUP_ONLY_SCENARIOS = {
    "dominant_contributor",
    "dual_dominant_contributors",
}


class GenerationError(Exception):
    pass


@dataclass(frozen=True)
class AcademicContext:
    work_type: str
    collaboration_mode: str
    expected_contributors: int
    actual_contributors: int

    def as_manifest(self):
        return {
            "work_type": self.work_type,
            "collaboration_mode": self.collaboration_mode,
            "expected_contributors": self.expected_contributors,
            "actual_contributors": self.actual_contributors,
        }


@dataclass(frozen=True)
class CommitGeneration:
    mode: str
    generated: int
    requested: int | None = None
    minimum: int | None = None
    maximum: int | None = None

    def as_manifest(self):
        if self.mode == "fixed":
            return {
                "mode": self.mode,
                "requested": self.requested,
                "generated": self.generated,
            }
        return {
            "mode": self.mode,
            "min": self.minimum,
            "max": self.maximum,
            "generated": self.generated,
        }


@dataclass(frozen=True)
class GenerationConfig:
    name: str
    scenario: str
    contributor_count: int
    commit_count: int | None
    duration_days: int
    start_date: date
    template: str = "generic_python"
    seed: int | None = None
    output_root: Path = DEFAULT_OUTPUT_ROOT
    work_type: str | None = None
    collaboration_mode: str | None = None
    expected_contributors: int | None = None
    commit_range: tuple[int, int] | None = None

    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise GenerationError("Repository name must not be empty.")
        if not VALID_NAME.fullmatch(self.name):
            raise GenerationError(
                "Repository name may only contain letters, numbers, dots, "
                "underscores, and hyphens."
            )
        if self.scenario not in available_scenarios():
            allowed = ", ".join(available_scenarios())
            raise GenerationError(
                f"Unknown scenario: {self.scenario}. Available scenarios: {allowed}"
            )
        if self.template not in available_templates():
            raise GenerationError(f"Unknown template: {self.template}")
        self._validate_positive_integer(self.contributor_count, "contributors")
        self._validate_commit_selection()
        self._validate_positive_integer(self.duration_days, "days")
        if not isinstance(self.start_date, date):
            raise GenerationError("Start date must be a valid date.")
        academic_context = self.resolve_academic_context()
        if academic_context.work_type not in WORK_TYPES:
            allowed = ", ".join(WORK_TYPES)
            raise GenerationError(
                f"Unknown work type: {academic_context.work_type}. "
                f"Available work types: {allowed}"
            )
        if academic_context.collaboration_mode not in COLLABORATION_MODES:
            allowed = ", ".join(COLLABORATION_MODES)
            raise GenerationError(
                "Unknown collaboration mode: "
                f"{academic_context.collaboration_mode}. "
                f"Available collaboration modes: {allowed}"
            )
        self._validate_positive_integer(
            academic_context.expected_contributors,
            "expected contributors",
        )
        if (
            academic_context.collaboration_mode == "individual"
            and academic_context.expected_contributors != 1
        ):
            raise GenerationError(
                "Individual work must expect exactly one contributor."
            )
        if (
            academic_context.collaboration_mode == "group"
            and academic_context.expected_contributors < 2
        ):
            raise GenerationError(
                "Group work must expect at least two contributors."
            )
        if (
            academic_context.collaboration_mode == "individual"
            and self.scenario in GROUP_ONLY_SCENARIOS
        ):
            raise GenerationError(
                f"Scenario '{self.scenario}' requires a group collaboration context."
            )

    def select_commit_generation(self):
        if self.commit_count is not None:
            return CommitGeneration(
                mode="fixed",
                requested=self.commit_count,
                generated=self.commit_count,
            )

        minimum, maximum = self.commit_range
        generated = random.Random(self.seed).randint(minimum, maximum)
        return CommitGeneration(
            mode="random_range",
            minimum=minimum,
            maximum=maximum,
            generated=generated,
        )

    def resolve_academic_context(self):
        collaboration_mode = self.collaboration_mode
        if collaboration_mode is None:
            collaboration_mode = (
                "individual" if self.contributor_count == 1 else "group"
            )
        expected_contributors = self.expected_contributors
        if expected_contributors is None:
            expected_contributors = (
                1
                if collaboration_mode == "individual"
                else self.contributor_count
            )
        return AcademicContext(
            work_type=self.work_type if self.work_type is not None else "assignment",
            collaboration_mode=collaboration_mode,
            expected_contributors=expected_contributors,
            actual_contributors=self.contributor_count,
        )

    def _validate_positive_integer(self, value, label):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise GenerationError(f"{label} must be greater than zero.")

    def _validate_commit_selection(self):
        if self.commit_count is not None and self.commit_range is not None:
            raise GenerationError(
                "Use either --commits or --commits-range, not both."
            )
        if self.commit_count is None and self.commit_range is None:
            raise GenerationError(
                "Use either --commits or --commits-range."
            )
        if self.commit_count is not None:
            self._validate_positive_integer(self.commit_count, "commits")
            return
        if (
            not isinstance(self.commit_range, (tuple, list))
            or len(self.commit_range) != 2
        ):
            raise GenerationError(
                "--commits-range requires exactly two integers: MIN MAX."
            )
        minimum, maximum = self.commit_range
        self._validate_positive_integer(minimum, "minimum commits")
        self._validate_positive_integer(maximum, "maximum commits")
        if minimum > maximum:
            raise GenerationError(
                "--commits-range MIN must be less than or equal to MAX."
            )


@dataclass(frozen=True)
class GenerationResult:
    name: str
    template: str
    scenario: str
    contributor_count: int
    commit_count: int
    duration_days: int
    academic_context: AcademicContext
    commit_generation: CommitGeneration
    path: Path
    expected_commit_distribution: dict[str, int]


class SyntheticRepositoryGenerator:
    def generate(self, config):
        config.validate()
        commit_generation = config.select_commit_generation()
        academic_context = config.resolve_academic_context()
        project_template = get_template(config.template)
        scenario_planner = get_scenario(config.scenario)
        output_root = Path(config.output_root).resolve()
        destination = output_root / config.name
        if destination.exists():
            raise GenerationError(f"Destination already exists: {destination}")

        contributors = build_contributors(config.contributor_count, config.name)
        scenario_plan = scenario_planner(
            contributors=contributors,
            commit_count=commit_generation.generated,
            duration_days=config.duration_days,
            start_date=config.start_date,
            seed=config.seed,
        )
        plan = scenario_plan.commits
        distribution = Counter(item.contributor.name for item in plan)

        output_root.mkdir(parents=True, exist_ok=True)
        GitManager.ensure_available()
        try:
            with tempfile.TemporaryDirectory(
                prefix=".tmp-", dir=output_root
            ) as temporary_directory:
                repository_path = Path(temporary_directory) / config.name
                repository_path.mkdir()
                self._write_manifest(
                    repository_path,
                    config,
                    contributors,
                    distribution,
                    project_template,
                    scenario_plan.ground_truth,
                    academic_context,
                    commit_generation,
                )

                git = GitManager(repository_path)
                git.initialize()
                for commit_number, planned_commit in enumerate(plan, start=1):
                    message = project_template.apply_step(
                        repository_path,
                        commit_number,
                    )
                    git.commit_all(
                        message=message,
                        contributor=planned_commit.contributor,
                        committed_at=planned_commit.committed_at,
                    )

                shutil.move(str(repository_path), str(destination))
        except (GitCommandError, OSError, ValueError) as exc:
            raise GenerationError(str(exc)) from exc

        return GenerationResult(
            name=config.name,
            template=config.template,
            scenario=config.scenario,
            contributor_count=config.contributor_count,
            commit_count=commit_generation.generated,
            duration_days=config.duration_days,
            academic_context=academic_context,
            commit_generation=commit_generation,
            path=destination,
            expected_commit_distribution={
                contributor.name: distribution.get(contributor.name, 0)
                for contributor in contributors
            },
        )

    def _write_manifest(
        self,
        repository_path,
        config,
        contributors,
        distribution,
        project_template,
        scenario_ground_truth,
        academic_context,
        commit_generation,
    ):
        manifest = {
            "synthetic": True,
            "template": config.template,
            "scenario": config.scenario,
            "contributors": config.contributor_count,
            "requested_commits": commit_generation.generated,
            "commit_generation": commit_generation.as_manifest(),
            "duration_days": config.duration_days,
            "start_date": config.start_date.isoformat(),
            "seed": config.seed,
            "identities": [
                {
                    "synthetic_student_id": contributor.synthetic_student_id,
                    "name": contributor.name,
                    "email": contributor.email,
                }
                for contributor in contributors
            ],
            "expected_commit_distribution": {
                contributor.name: distribution.get(contributor.name, 0)
                for contributor in contributors
            },
            "scenario_ground_truth": scenario_ground_truth,
            "academic_context": academic_context.as_manifest(),
            "project": project_template.metadata.as_manifest(),
        }
        manifest_path = repository_path / "synthetic_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )
