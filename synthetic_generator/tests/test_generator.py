from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from synthetic_generator.generator import (
    GenerationConfig,
    GenerationError,
    SyntheticRepositoryGenerator,
)
from synthetic_generator.scenarios import build_contributors, plan_balanced


GIT_AVAILABLE = shutil.which("git") is not None


class GenerationConfigTests(unittest.TestCase):
    def setUp(self):
        self.valid_config = GenerationConfig(
            name="synthetic-balanced-test",
            scenario="balanced",
            contributor_count=4,
            commit_count=20,
            duration_days=14,
            start_date=date(2026, 3, 1),
            seed=42,
        )

    def test_rejects_invalid_parameters(self):
        invalid_configs = (
            replace(self.valid_config, name=""),
            replace(self.valid_config, name="../outside"),
            replace(self.valid_config, scenario="unknown"),
            replace(self.valid_config, contributor_count=0),
            replace(self.valid_config, commit_count=0),
            replace(self.valid_config, duration_days=0),
        )

        for config in invalid_configs:
            with self.subTest(config=config):
                with self.assertRaises(GenerationError):
                    config.validate()

    def test_balanced_plan_is_reproducible_and_even(self):
        contributors = build_contributors(4)

        first = plan_balanced(
            contributors, 22, 14, date(2026, 3, 1), seed=42
        )
        second = plan_balanced(
            contributors, 22, 14, date(2026, 3, 1), seed=42
        )

        self.assertEqual(first, second)
        distribution = Counter(item.contributor.name for item in first)
        self.assertLessEqual(max(distribution.values()) - min(distribution.values()), 1)
        self.assertGreater(first[-1].committed_at, first[0].committed_at)


@unittest.skipUnless(GIT_AVAILABLE, "Git executable is required")
class SyntheticRepositoryGeneratorTests(unittest.TestCase):
    def test_existing_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            (output_root / "existing").mkdir()
            config = self._config(output_root, name="existing", commit_count=1)

            with self.assertRaisesRegex(GenerationError, "already exists"):
                SyntheticRepositoryGenerator().generate(config)

    def test_generates_git_repository_manifest_history_and_authors(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            config = self._config(output_root)

            result = SyntheticRepositoryGenerator().generate(config)

            self.assertTrue((result.path / ".git").is_dir())
            manifest_path = result.path / "synthetic_manifest.json"
            self.assertTrue(manifest_path.is_file())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertTrue(manifest["synthetic"])
            self.assertEqual(manifest["scenario"], "balanced")
            self.assertEqual(manifest["requested_commits"], 20)
            self.assertEqual(
                manifest["expected_commit_distribution"],
                {
                    "Student 1": 5,
                    "Student 2": 5,
                    "Student 3": 5,
                    "Student 4": 5,
                },
            )

            self.assertEqual(self._git(result.path, "rev-list", "--count", "HEAD"), "20")
            tracked_files = self._git(result.path, "ls-files").splitlines()
            self.assertIn(".gitignore", tracked_files)
            self.assertIn("synthetic_manifest.json", tracked_files)
            self.assertFalse(
                any(
                    "__pycache__" in file or file.endswith((".pyc", ".pyo"))
                    for file in tracked_files
                )
            )

            authors = set(
                self._git(result.path, "log", "--format=%an|%ae").splitlines()
            )
            self.assertEqual(
                authors,
                {
                    "Student 1|student1@example.test",
                    "Student 2|student2@example.test",
                    "Student 3|student3@example.test",
                    "Student 4|student4@example.test",
                },
            )

            timestamps = [
                datetime.fromisoformat(value)
                for value in self._git(
                    result.path, "log", "--reverse", "--format=%aI"
                ).splitlines()
            ]
            self.assertEqual(timestamps[0].date(), config.start_date)
            self.assertEqual(
                timestamps[-1].date(),
                config.start_date + timedelta(days=config.duration_days - 1),
            )
            self.assertTrue(all(first < second for first, second in zip(timestamps, timestamps[1:])))

    def _config(self, output_root, *, name="generated", commit_count=20):
        return GenerationConfig(
            name=name,
            scenario="balanced",
            contributor_count=4,
            commit_count=commit_count,
            duration_days=14,
            start_date=date(2026, 3, 1),
            seed=42,
            output_root=output_root,
        )

    def _git(self, repository_path, *arguments):
        completed = subprocess.run(
            ["git", *arguments],
            cwd=repository_path,
            capture_output=True,
            text=True,
            check=True,
        )
        return completed.stdout.strip()


if __name__ == "__main__":
    unittest.main()
