from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
import shutil
import textwrap


@dataclass(frozen=True)
class TemplateMetadata:
    project_type: str
    domain: str
    features: tuple[str, ...]

    def as_manifest(self):
        return {
            "type": self.project_type,
            "domain": self.domain,
            "features": list(self.features),
        }


class ProjectTemplate(ABC):
    name: str
    metadata: TemplateMetadata

    @abstractmethod
    def apply_step(self, repository_path, step_number):
        """Apply one non-empty project evolution and return its commit message."""

    def _copy_assets(self, source, repository_path):
        shutil.copytree(
            source,
            repository_path,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"),
        )

    def _write(self, repository_path, relative_path, content):
        path = Path(repository_path) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        normalized = textwrap.dedent(content).lstrip("\n").rstrip() + "\n"
        path.write_text(normalized, encoding="utf-8", newline="\n")

    def _append(self, repository_path, relative_path, content):
        path = Path(repository_path) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        normalized = textwrap.dedent(content).strip("\n") + "\n"
        with path.open("a", encoding="utf-8", newline="\n") as file:
            if path.stat().st_size:
                file.write("\n")
            file.write(normalized)

    def _replace(self, repository_path, relative_path, old, new):
        path = Path(repository_path) / relative_path
        content = path.read_text(encoding="utf-8")
        if old not in content:
            raise ValueError(f"Expected template content was not found in {path}.")
        path.write_text(content.replace(old, new), encoding="utf-8", newline="\n")
