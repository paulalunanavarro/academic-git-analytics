from collections import Counter
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import re
import shutil
import tempfile

from .git_manager import GitCommandError, GitManager
from .scenarios import build_contributors, plan_balanced


PACKAGE_ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT_ROOT = PACKAGE_ROOT / "output"
DEFAULT_TEMPLATE = PACKAGE_ROOT / "templates" / "python_project"
VALID_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class GenerationError(Exception):
    pass


@dataclass(frozen=True)
class GenerationConfig:
    name: str
    scenario: str
    contributor_count: int
    commit_count: int
    duration_days: int
    start_date: date
    seed: int | None = None
    output_root: Path = DEFAULT_OUTPUT_ROOT

    def validate(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise GenerationError("Repository name must not be empty.")
        if not VALID_NAME.fullmatch(self.name):
            raise GenerationError(
                "Repository name may only contain letters, numbers, dots, "
                "underscores, and hyphens."
            )
        if self.scenario != "balanced":
            raise GenerationError(f"Unknown scenario: {self.scenario}")
        self._validate_positive_integer(self.contributor_count, "contributors")
        self._validate_positive_integer(self.commit_count, "commits")
        self._validate_positive_integer(self.duration_days, "days")
        if not isinstance(self.start_date, date):
            raise GenerationError("Start date must be a valid date.")

    def _validate_positive_integer(self, value, label):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise GenerationError(f"{label} must be greater than zero.")


@dataclass(frozen=True)
class GenerationResult:
    name: str
    scenario: str
    contributor_count: int
    commit_count: int
    duration_days: int
    path: Path
    expected_commit_distribution: dict[str, int]


class SyntheticRepositoryGenerator:
    def __init__(self, template_path=DEFAULT_TEMPLATE):
        self.template_path = Path(template_path)

    def generate(self, config):
        config.validate()
        output_root = Path(config.output_root).resolve()
        destination = output_root / config.name
        if destination.exists():
            raise GenerationError(f"Destination already exists: {destination}")
        if not self.template_path.is_dir():
            raise GenerationError(f"Template does not exist: {self.template_path}")

        contributors = build_contributors(config.contributor_count)
        plan = plan_balanced(
            contributors=contributors,
            commit_count=config.commit_count,
            duration_days=config.duration_days,
            start_date=config.start_date,
            seed=config.seed,
        )
        distribution = Counter(item.contributor.name for item in plan)

        output_root.mkdir(parents=True, exist_ok=True)
        GitManager.ensure_available()
        try:
            with tempfile.TemporaryDirectory(
                prefix=f".{config.name}-", dir=output_root
            ) as temporary_directory:
                repository_path = Path(temporary_directory) / config.name
                shutil.copytree(
                    self.template_path,
                    repository_path,
                    ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"),
                )
                self._write_manifest(
                    repository_path, config, contributors, distribution
                )

                git = GitManager(repository_path)
                git.initialize()
                for commit_number, planned_commit in enumerate(plan, start=1):
                    message = "Initialize synthetic academic project"
                    if commit_number > 1:
                        message = self._apply_evolution(
                            repository_path,
                            commit_number,
                            planned_commit.contributor.name,
                        )
                    git.commit_all(
                        message=message,
                        contributor=planned_commit.contributor,
                        committed_at=planned_commit.committed_at,
                    )

                shutil.move(str(repository_path), str(destination))
        except (GitCommandError, OSError) as exc:
            raise GenerationError(str(exc)) from exc

        return GenerationResult(
            name=config.name,
            scenario=config.scenario,
            contributor_count=config.contributor_count,
            commit_count=config.commit_count,
            duration_days=config.duration_days,
            path=destination,
            expected_commit_distribution={
                contributor.name: distribution.get(contributor.name, 0)
                for contributor in contributors
            },
        )

    def _write_manifest(self, repository_path, config, contributors, distribution):
        manifest = {
            "synthetic": True,
            "scenario": config.scenario,
            "contributors": config.contributor_count,
            "requested_commits": config.commit_count,
            "duration_days": config.duration_days,
            "start_date": config.start_date.isoformat(),
            "seed": config.seed,
            "identities": [
                {"name": contributor.name, "email": contributor.email}
                for contributor in contributors
            ],
            "expected_commit_distribution": {
                contributor.name: distribution.get(contributor.name, 0)
                for contributor in contributors
            },
        }
        manifest_path = repository_path / "synthetic_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n",
            encoding="utf-8",
        )

    def _apply_evolution(self, repository_path, commit_number, contributor_name):
        action = (commit_number - 2) % 5
        if action == 0:
            path = repository_path / "src" / "services.py"
            self._append(
                path,
                f"\n\ndef generated_service_{commit_number}(value):\n"
                f"    return value + {commit_number}\n",
            )
            return f"Add service helper for step {commit_number}"
        if action == 1:
            path = repository_path / "src" / "models.py"
            self._append(
                path,
                f"\nMILESTONE_{commit_number} = \"completed\"\n",
            )
            return f"Record model milestone {commit_number}"
        if action == 2:
            path = repository_path / "tests" / "test_main.py"
            self._append(
                path,
                f"\n\ndef test_generated_step_{commit_number}():\n"
                f"    assert {commit_number} > 0\n",
            )
            return f"Add test for step {commit_number}"
        if action == 3:
            path = repository_path / "README.md"
            self._append(
                path,
                f"\n- Step {commit_number} completed by {contributor_name}.\n",
            )
            return f"Document progress for step {commit_number}"

        docs_path = repository_path / "docs"
        docs_path.mkdir(exist_ok=True)
        path = docs_path / f"progress_{commit_number:03d}.md"
        path.write_text(
            f"# Progress {commit_number}\n\n"
            f"Synthetic work completed by {contributor_name}.\n",
            encoding="utf-8",
        )
        return f"Add progress note for step {commit_number}"

    def _append(self, path, content):
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(content)
