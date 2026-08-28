from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from synthetic_generator.generator import (
    AcademicContext,
    CommitGeneration,
    GenerationConfig,
    GenerationError,
    SyntheticRepositoryGenerator,
)
from synthetic_generator.scenarios import (
    available_scenarios,
    build_contributors,
    plan_balanced,
)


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
            replace(self.valid_config, template="unknown"),
            replace(self.valid_config, contributor_count=0),
            replace(self.valid_config, commit_count=0),
            replace(self.valid_config, duration_days=0),
            replace(self.valid_config, work_type="unknown"),
            replace(self.valid_config, collaboration_mode="unknown"),
            replace(self.valid_config, expected_contributors=0),
        )

        for config in invalid_configs:
            with self.subTest(config=config):
                with self.assertRaises(GenerationError):
                    config.validate()

    def test_unknown_template_has_specific_error(self):
        with self.assertRaisesRegex(GenerationError, "Unknown template"):
            replace(self.valid_config, template="missing_template").validate()

    def test_fixed_commit_generation_preserves_requested_count(self):
        self.valid_config.validate()

        with patch("synthetic_generator.generator.random.Random") as random_class:
            selection = self.valid_config.select_commit_generation()

        self.assertEqual(
            selection,
            CommitGeneration(mode="fixed", requested=20, generated=20),
        )
        random_class.assert_not_called()

    def test_random_commit_generation_is_seeded_and_inclusive(self):
        config = replace(
            self.valid_config,
            commit_count=None,
            commit_range=(25, 60),
        )
        same = replace(config)
        different_seed = replace(config, seed=43)

        for candidate in (config, same, different_seed):
            candidate.validate()

        first = config.select_commit_generation()
        second = same.select_commit_generation()
        different = different_seed.select_commit_generation()
        self.assertEqual(first, second)
        self.assertEqual(first.generated, 32)
        self.assertEqual(different.generated, 27)
        self.assertNotEqual(first.generated, different.generated)
        self.assertGreaterEqual(first.generated, 25)
        self.assertLessEqual(first.generated, 60)

    def test_equal_commit_range_bounds_generate_that_exact_count(self):
        config = replace(
            self.valid_config,
            commit_count=None,
            commit_range=(40, 40),
        )

        config.validate()

        self.assertEqual(config.select_commit_generation().generated, 40)

    def test_rejects_invalid_commit_selections(self):
        cases = (
            (
                replace(self.valid_config, commit_range=(20, 40)),
                "not both",
            ),
            (
                replace(self.valid_config, commit_count=None),
                "either --commits or --commits-range",
            ),
            (
                replace(
                    self.valid_config,
                    commit_count=None,
                    commit_range=(0, 40),
                ),
                "minimum commits must be greater than zero",
            ),
            (
                replace(
                    self.valid_config,
                    commit_count=None,
                    commit_range=(-5, 40),
                ),
                "minimum commits must be greater than zero",
            ),
            (
                replace(
                    self.valid_config,
                    commit_count=None,
                    commit_range=(20, -1),
                ),
                "maximum commits must be greater than zero",
            ),
            (
                replace(
                    self.valid_config,
                    commit_count=None,
                    commit_range=(60, 20),
                ),
                "MIN must be less than or equal to MAX",
            ),
        )

        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(GenerationError, message):
                    config.validate()

    def test_legacy_context_is_inferred_from_actual_contributors(self):
        group_context = self.valid_config.resolve_academic_context()
        individual_context = replace(
            self.valid_config,
            contributor_count=1,
        ).resolve_academic_context()

        self.assertEqual(
            group_context,
            AcademicContext("assignment", "group", 4, 4),
        )
        self.assertEqual(
            individual_context,
            AcademicContext("assignment", "individual", 1, 1),
        )

    def test_group_context_allows_fewer_actual_than_expected_contributors(self):
        config = replace(
            self.valid_config,
            contributor_count=1,
            collaboration_mode="group",
            expected_contributors=4,
        )

        config.validate()

        self.assertEqual(
            config.resolve_academic_context(),
            AcademicContext("assignment", "group", 4, 1),
        )

    def test_rejects_invalid_academic_contexts(self):
        cases = (
            (
                replace(
                    self.valid_config,
                    collaboration_mode="individual",
                    expected_contributors=2,
                ),
                "Individual work must expect exactly one contributor",
            ),
            (
                replace(
                    self.valid_config,
                    collaboration_mode="individual",
                    expected_contributors=4,
                ),
                "Individual work must expect exactly one contributor",
            ),
            (
                replace(
                    self.valid_config,
                    collaboration_mode="group",
                    expected_contributors=1,
                ),
                "Group work must expect at least two contributors",
            ),
        )

        for config, message in cases:
            with self.subTest(config=config):
                with self.assertRaisesRegex(GenerationError, message):
                    config.validate()

    def test_individual_context_rejects_group_only_scenarios(self):
        for scenario in (
            "dominant_contributor",
            "dual_dominant_contributors",
        ):
            with self.subTest(scenario=scenario):
                config = replace(
                    self.valid_config,
                    scenario=scenario,
                    contributor_count=1,
                    collaboration_mode="individual",
                    expected_contributors=1,
                )

                with self.assertRaisesRegex(
                    GenerationError,
                    f"Scenario '{scenario}' requires a group collaboration context",
                ):
                    config.validate()

    def test_balanced_plan_is_reproducible_and_even(self):
        contributors = build_contributors(4, "synthetic-plan")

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

    def test_synthetic_identities_are_repository_scoped_and_deterministic(self):
        first = build_contributors(2, "AII_Balanced-01")
        repeated = build_contributors(2, "AII_Balanced-01")
        other_repository = build_contributors(2, "aii-irregular-01")

        self.assertEqual(first, repeated)
        self.assertEqual([item.name for item in first], ["Student 1", "Student 2"])
        self.assertEqual(
            [item.synthetic_student_id for item in first],
            ["SYN-aii_balanced-01-01", "SYN-aii_balanced-01-02"],
        )
        self.assertEqual(
            [item.email for item in first],
            [
                "student1.aii_balanced-01@example.test",
                "student2.aii_balanced-01@example.test",
            ],
        )
        self.assertTrue(all(item.email.endswith("@example.test") for item in first))
        self.assertTrue(
            set(item.synthetic_student_id for item in first).isdisjoint(
                item.synthetic_student_id for item in other_repository
            )
        )


@unittest.skipUnless(GIT_AVAILABLE, "Git executable is required")
class SyntheticRepositoryGeneratorTests(unittest.TestCase):
    def test_random_range_generates_selected_git_history_and_manifest(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = self._config(
                Path(temporary_directory),
                name="random-commits",
                commit_count=None,
                commit_range=(25, 60),
            )

            result = SyntheticRepositoryGenerator().generate(config)

            actual_count = int(
                self._git(result.path, "rev-list", "--count", "HEAD")
            )
            manifest = json.loads(
                (result.path / "synthetic_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(actual_count, 32)
            self.assertEqual(result.commit_count, actual_count)
            self.assertEqual(manifest["requested_commits"], actual_count)
            self.assertEqual(
                manifest["commit_generation"],
                {
                    "mode": "random_range",
                    "min": 25,
                    "max": 60,
                    "generated": actual_count,
                },
            )

    def test_random_range_is_reproducible_for_complete_planning(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            results = []
            for suffix in ("a", "b"):
                config = self._config(
                    output_root,
                    name=f"random-seed-{suffix}",
                    commit_count=None,
                    commit_range=(25, 60),
                )
                results.append(SyntheticRepositoryGenerator().generate(config))

            self.assertEqual(results[0].commit_count, results[1].commit_count)
            first_plan = self._git(
                results[0].path,
                "log",
                "--reverse",
                "--format=%an|%aI",
            )
            second_plan = self._git(
                results[1].path,
                "log",
                "--reverse",
                "--format=%an|%aI",
            )
            self.assertEqual(first_plan, second_plan)

    def test_random_range_works_with_every_scenario(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            for scenario in available_scenarios():
                with self.subTest(scenario=scenario):
                    config = self._config(
                        output_root,
                        name=f"random-{scenario}",
                        scenario=scenario,
                        commit_count=None,
                        commit_range=(7, 7),
                        duration_days=10,
                    )

                    result = SyntheticRepositoryGenerator().generate(config)

                    self.assertEqual(result.commit_count, 7)
                    self.assertEqual(
                        self._git(result.path, "rev-list", "--count", "HEAD"),
                        "7",
                    )
                    manifest = json.loads(
                        (result.path / "synthetic_manifest.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    self.assertEqual(
                        manifest["scenario_ground_truth"]["behavior"],
                        scenario,
                    )
                    if scenario == "balanced":
                        self.assertEqual(
                            sorted(result.expected_commit_distribution.values()),
                            [1, 2, 2, 2],
                        )
                    elif scenario == "dominant_contributor":
                        self.assertEqual(
                            result.expected_commit_distribution["Student 1"],
                            5,
                        )
                    elif scenario == "dual_dominant_contributors":
                        self.assertEqual(
                            result.expected_commit_distribution["Student 1"]
                            + result.expected_commit_distribution["Student 2"],
                            6,
                        )

    def test_random_range_works_with_individual_context(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            config = self._config(
                Path(temporary_directory),
                name="individual-random",
                contributor_count=1,
                commit_count=None,
                commit_range=(20, 45),
                work_type="exam",
                collaboration_mode="individual",
                expected_contributors=1,
            )

            result = SyntheticRepositoryGenerator().generate(config)

            self.assertEqual(result.commit_count, 40)
            authors = set(
                self._git(result.path, "log", "--format=%an").splitlines()
            )
            self.assertEqual(authors, {"Student 1"})
            manifest = json.loads(
                (result.path / "synthetic_manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(manifest["academic_context"]["actual_contributors"], 1)
            self.assertEqual(manifest["commit_generation"]["generated"], 40)

    def test_individual_context_generates_with_supported_scenarios(self):
        supported_scenarios = (
            "balanced",
            "last_minute",
            "irregular",
            "low_activity",
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            for scenario in supported_scenarios:
                with self.subTest(scenario=scenario):
                    identity_slug = f"individual-{scenario}"
                    config = self._config(
                        output_root,
                        name=f"individual-{scenario}",
                        scenario=scenario,
                        contributor_count=1,
                        commit_count=5,
                        work_type="exam",
                        collaboration_mode="individual",
                        expected_contributors=1,
                    )

                    result = SyntheticRepositoryGenerator().generate(config)

                    authors = set(
                        self._git(result.path, "log", "--format=%an|%ae").splitlines()
                    )
                    self.assertEqual(
                        authors,
                        {f"Student 1|student1.{identity_slug}@example.test"},
                    )
                    manifest = json.loads(
                        (result.path / "synthetic_manifest.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    self.assertEqual(len(manifest["identities"]), 1)
                    self.assertEqual(
                        manifest["identities"][0],
                        {
                            "synthetic_student_id": f"SYN-{identity_slug}-01",
                            "name": "Student 1",
                            "email": f"student1.{identity_slug}@example.test",
                        },
                    )
                    self.assertEqual(
                        manifest["academic_context"],
                        {
                            "work_type": "exam",
                            "collaboration_mode": "individual",
                            "expected_contributors": 1,
                            "actual_contributors": 1,
                        },
                    )

    def test_group_context_records_expected_and_actual_contributors_separately(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            config = self._config(
                output_root,
                name="group-one-active",
                contributor_count=1,
                collaboration_mode="group",
                expected_contributors=4,
            )

            result = SyntheticRepositoryGenerator().generate(config)

            manifest = json.loads(
                (result.path / "synthetic_manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                manifest["academic_context"],
                {
                    "work_type": "assignment",
                    "collaboration_mode": "group",
                    "expected_contributors": 4,
                    "actual_contributors": 1,
                },
            )
            self.assertEqual(
                manifest["identities"],
                [
                    {
                        "synthetic_student_id": "SYN-group-one-active-01",
                        "name": "Student 1",
                        "email": "student1.group-one-active@example.test",
                    }
                ],
            )
            self.assertEqual(
                result.expected_commit_distribution,
                {"Student 1": config.commit_count},
            )

    def test_every_scenario_generates_with_the_generic_template(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            for scenario in available_scenarios():
                with self.subTest(scenario=scenario):
                    config = self._config(
                        output_root,
                        name=f"generic-{scenario}",
                        commit_count=3,
                        duration_days=5,
                        scenario=scenario,
                    )

                    result = SyntheticRepositoryGenerator().generate(config)

                    self.assertEqual(
                        self._git(result.path, "rev-list", "--count", "HEAD"),
                        "3",
                    )
                    manifest = json.loads(
                        (result.path / "synthetic_manifest.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    self.assertEqual(manifest["scenario"], scenario)
                    self.assertEqual(
                        manifest["scenario_ground_truth"]["behavior"],
                        scenario,
                    )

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
            self.assertEqual(manifest["template"], "generic_python")
            self.assertEqual(manifest["scenario"], "balanced")
            self.assertEqual(
                manifest["academic_context"],
                {
                    "work_type": "assignment",
                    "collaboration_mode": "group",
                    "expected_contributors": 4,
                    "actual_contributors": 4,
                },
            )
            self.assertEqual(manifest["requested_commits"], 20)
            self.assertEqual(
                manifest["commit_generation"],
                {"mode": "fixed", "requested": 20, "generated": 20},
            )
            self.assertEqual(
                manifest["expected_commit_distribution"],
                {
                    "Student 1": 5,
                    "Student 2": 5,
                    "Student 3": 5,
                    "Student 4": 5,
                },
            )
            self.assertEqual(
                manifest["identities"],
                [
                    {
                        "synthetic_student_id": f"SYN-generated-{index:02d}",
                        "name": f"Student {index}",
                        "email": f"student{index}.generated@example.test",
                    }
                    for index in range(1, 5)
                ],
            )
            self.assertEqual(
                manifest["scenario_ground_truth"]["behavior"],
                "balanced",
            )
            self.assertEqual(
                manifest["scenario_ground_truth"]["actual_distribution"],
                {
                    "Student 1": 0.25,
                    "Student 2": 0.25,
                    "Student 3": 0.25,
                    "Student 4": 0.25,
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
                    "Student 1|student1.generated@example.test",
                    "Student 2|student2.generated@example.test",
                    "Student 3|student3.generated@example.test",
                    "Student 4|student4.generated@example.test",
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

    def test_generates_incremental_aii_django_retrieval_project(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            config = self._config(
                output_root,
                name="aii-balanced",
                commit_count=40,
                template="aii_django_retrieval",
                duration_days=30,
            )

            result = SyntheticRepositoryGenerator().generate(config)

            expected_paths = {
                "manage.py",
                "requirements.txt",
                "synthetic_project/settings.py",
                "synthetic_project/urls.py",
                "catalog/models.py",
                "catalog/views.py",
                "catalog/urls.py",
                "catalog/search_index.py",
                "catalog/recommendations.py",
                "catalog/tests.py",
                "catalog/migrations/0001_initial.py",
                "catalog/templates/catalog/base.html",
                "catalog/templates/catalog/index.html",
                "catalog/templates/catalog/list.html",
                "catalog/templates/catalog/detail.html",
                "scraping/scraper.py",
                "scraping/importer.py",
                "synthetic_manifest.json",
            }
            tracked_paths = set(self._git(result.path, "ls-files").splitlines())
            self.assertTrue(expected_paths.issubset(tracked_paths))
            self.assertEqual(result.template, "aii_django_retrieval")
            self.assertEqual(self._git(result.path, "rev-list", "--count", "HEAD"), "40")

            manifest = json.loads(
                (result.path / "synthetic_manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["template"], "aii_django_retrieval")
            self.assertEqual(manifest["project"]["type"], "django_web_application")
            self.assertEqual(manifest["project"]["domain"], "cultural_events")
            self.assertIn("recommendations", manifest["project"]["features"])

            distribution = Counter(
                self._git(result.path, "log", "--format=%an").splitlines()
            )
            self.assertEqual(
                distribution,
                {
                    "Student 1": 10,
                    "Student 2": 10,
                    "Student 3": 10,
                    "Student 4": 10,
                },
            )

            commit_hashes = self._git(
                result.path, "rev-list", "--reverse", "HEAD"
            ).splitlines()
            for commit_hash in commit_hashes:
                with self.subTest(commit=commit_hash):
                    changed_files = self._git(
                        result.path,
                        "diff-tree",
                        "--root",
                        "--no-commit-id",
                        "--name-only",
                        "-r",
                        commit_hash,
                    )
                    self.assertTrue(changed_files)

            first_commit = commit_hashes[0]
            first_paths = set(
                self._git(
                    result.path,
                    "ls-tree",
                    "-r",
                    "--name-only",
                    first_commit,
                ).splitlines()
            )
            self.assertIn("manage.py", first_paths)
            self.assertNotIn("catalog/models.py", first_paths)

            completed = subprocess.run(
                ["python", "manage.py", "test", "-v", "0"],
                cwd=result.path,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def _config(
        self,
        output_root,
        *,
        name="generated",
        commit_count=20,
        template="generic_python",
        duration_days=14,
        scenario="balanced",
        contributor_count=4,
        work_type=None,
        collaboration_mode=None,
        expected_contributors=None,
        commit_range=None,
    ):
        return GenerationConfig(
            name=name,
            template=template,
            scenario=scenario,
            contributor_count=contributor_count,
            commit_count=commit_count,
            duration_days=duration_days,
            start_date=date(2026, 3, 1),
            seed=42,
            output_root=output_root,
            work_type=work_type,
            collaboration_mode=collaboration_mode,
            expected_contributors=expected_contributors,
            commit_range=commit_range,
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
