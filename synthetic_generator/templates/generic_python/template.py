from pathlib import Path

from ..base import ProjectTemplate, TemplateMetadata


ASSETS = Path(__file__).resolve().parent / "assets"


class GenericPythonTemplate(ProjectTemplate):
    name = "generic_python"
    metadata = TemplateMetadata(
        project_type="python_application",
        domain="academic_results",
        features=("services", "tests", "documentation"),
    )

    def apply_step(self, repository_path, step_number):
        if step_number == 1:
            self._copy_assets(ASSETS, repository_path)
            return "Initialize synthetic academic project"

        action = (step_number - 2) % 5
        if action == 0:
            self._append(
                repository_path,
                "src/services.py",
                f"""
                def generated_service_{step_number}(value):
                    return value + {step_number}
                """,
            )
            return f"Add service helper for step {step_number}"
        if action == 1:
            self._append(
                repository_path,
                "src/models.py",
                f'MILESTONE_{step_number} = "completed"',
            )
            return f"Record model milestone {step_number}"
        if action == 2:
            self._append(
                repository_path,
                "tests/test_main.py",
                f"""
                def test_generated_step_{step_number}():
                    assert {step_number} > 0
                """,
            )
            return f"Add test for step {step_number}"
        if action == 3:
            self._append(
                repository_path,
                "README.md",
                f"- Development step {step_number} completed.",
            )
            return f"Document progress for step {step_number}"

        self._write(
            repository_path,
            f"docs/progress_{step_number:03d}.md",
            f"""
            # Progress {step_number}

            The synthetic project completed development step {step_number}.
            """,
        )
        return f"Add progress note for step {step_number}"
