from collections import Counter
from contextlib import redirect_stderr
from datetime import date, timedelta
from io import StringIO
import unittest

from synthetic_generator.__main__ import build_parser
from synthetic_generator.generator import GenerationConfig, GenerationError
from synthetic_generator.scenarios import (
    available_scenarios,
    build_contributors,
    get_scenario,
)


START_DATE = date(2026, 3, 1)


class ScenarioRegistryTests(unittest.TestCase):
    def test_cli_accepts_exactly_one_commit_selection_mode(self):
        parser = build_parser()
        base = [
            "generate",
            "--name",
            "commit-selection-test",
            "--scenario",
            "balanced",
            "--contributors",
            "4",
            "--days",
            "30",
            "--start-date",
            "2026-03-01",
        ]

        fixed = parser.parse_args([*base, "--commits", "40"])
        ranged = parser.parse_args([*base, "--commits-range", "25", "60"])

        self.assertEqual(fixed.commits, 40)
        self.assertIsNone(fixed.commits_range)
        self.assertIsNone(ranged.commits)
        self.assertEqual(ranged.commits_range, [25, 60])

        invalid_arguments = (
            base,
            [*base, "--commits", "40", "--commits-range", "25", "60"],
            [*base, "--commits-range", "not-an-integer", "60"],
        )
        for arguments in invalid_arguments:
            with self.subTest(arguments=arguments):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    parser.parse_args(arguments)

    def test_all_scenarios_are_available_to_the_cli(self):
        expected = {
            "balanced",
            "last_minute",
            "dominant_contributor",
            "dual_dominant_contributors",
            "irregular",
            "low_activity",
        }

        self.assertEqual(set(available_scenarios()), expected)
        parser = build_parser()
        for scenario in expected:
            with self.subTest(scenario=scenario):
                arguments = parser.parse_args(
                    [
                        "generate",
                        "--name",
                        "scenario-test",
                        "--scenario",
                        scenario,
                        "--contributors",
                        "4",
                        "--commits",
                        "40",
                        "--days",
                        "30",
                        "--start-date",
                        "2026-03-01",
                    ]
                )
                self.assertEqual(arguments.scenario, scenario)

    def test_unknown_scenario_reports_the_allowed_values(self):
        config = GenerationConfig(
            name="unknown-scenario",
            scenario="does_not_exist",
            contributor_count=4,
            commit_count=40,
            duration_days=30,
            start_date=START_DATE,
        )

        with self.assertRaisesRegex(
            GenerationError,
            "Available scenarios: balanced.*last_minute.*low_activity",
        ):
            config.validate()


class ScenarioPlanningTests(unittest.TestCase):
    def test_balanced_remains_even_and_spans_the_period(self):
        plan = self._plan("balanced")

        self.assertEqual(self._distribution(plan), [10, 10, 10, 10])
        self.assertEqual(plan[0].committed_at.date(), START_DATE)
        self.assertEqual(plan[-1].committed_at.date(), START_DATE + timedelta(days=29))
        self.assertEqual(plan.ground_truth["behavior"], "balanced")

    def test_last_minute_concentrates_activity_at_the_end(self):
        plan = self._plan("last_minute")
        late_start = START_DATE + timedelta(days=24)
        late_count = sum(
            item.committed_at.date() >= late_start for item in plan
        )

        self.assertEqual(len(plan), 40)
        self.assertEqual(self._distribution(plan), [10, 10, 10, 10])
        self.assertGreaterEqual(late_count / len(plan), 0.75)
        self.assertEqual(late_count, 32)
        self.assertEqual(plan.ground_truth["actual_late_commit_fraction"], 0.8)
        self._assert_valid_dates(plan, 30)

    def test_dominant_contributor_has_seventy_percent_share(self):
        plan = self._plan("dominant_contributor")

        self.assertEqual(self._distribution(plan), [28, 4, 4, 4])
        self.assertEqual(plan.ground_truth["dominant_contributor"], "Student 1")
        self.assertEqual(plan.ground_truth["actual_dominant_share"], 0.7)
        self._assert_spans_period(plan, 30)

    def test_dual_dominant_contributors_share_eighty_percent(self):
        plan = self._plan("dual_dominant_contributors")

        self.assertEqual(self._distribution(plan), [16, 16, 4, 4])
        self.assertEqual(
            plan.ground_truth["dominant_contributors"],
            ["Student 1", "Student 2"],
        )
        self.assertEqual(plan.ground_truth["actual_top_two_share"], 0.8)
        late_start = START_DATE + timedelta(days=24)
        late_count = sum(
            item.committed_at.date() >= late_start for item in plan
        )
        self.assertLess(late_count / len(plan), 0.30)
        self._assert_spans_period(plan, 30)

    def test_dual_dominant_handles_contributor_edge_cases(self):
        expected_distributions = {
            1: [40],
            2: [20, 20],
            3: [16, 16, 8],
            4: [16, 16, 4, 4],
            5: [16, 16, 3, 3, 2],
        }

        for contributor_count, expected in expected_distributions.items():
            with self.subTest(contributor_count=contributor_count):
                plan = self._plan(
                    "dual_dominant_contributors",
                    contributor_count=contributor_count,
                )
                self.assertEqual(self._distribution(plan), expected)

    def test_irregular_has_multiple_bursts_and_a_significant_gap(self):
        plan = self._plan("irregular")

        self.assertEqual(len(plan), 40)
        self.assertEqual(self._distribution(plan), [10, 10, 10, 10])
        self.assertGreaterEqual(plan.ground_truth["burst_count"], 3)
        self.assertGreaterEqual(plan.ground_truth["max_inactive_gap_days"], 3)
        self.assertLess(plan.ground_truth["active_days"], 15)
        self._assert_valid_dates(plan, 30)

    def test_low_activity_uses_few_days_over_a_long_period(self):
        plan = self._plan("low_activity", duration_days=90)

        self.assertEqual(len(plan), 40)
        self.assertEqual(self._distribution(plan), [10, 10, 10, 10])
        self.assertLessEqual(plan.ground_truth["active_day_ratio"], 0.20)
        self.assertGreaterEqual(plan.ground_truth["max_inactive_gap_days"], 5)
        self._assert_valid_dates(plan, 90)

    def test_every_scenario_is_reproducible_and_respects_general_invariants(self):
        cases = (
            (1, 1, 1),
            (4, 3, 2),
            (5, 257, 17),
        )
        for scenario in available_scenarios():
            for contributor_count, commit_count, duration_days in cases:
                with self.subTest(
                    scenario=scenario,
                    contributors=contributor_count,
                    commits=commit_count,
                    days=duration_days,
                ):
                    first = self._plan(
                        scenario,
                        contributor_count=contributor_count,
                        commit_count=commit_count,
                        duration_days=duration_days,
                    )
                    second = self._plan(
                        scenario,
                        contributor_count=contributor_count,
                        commit_count=commit_count,
                        duration_days=duration_days,
                    )
                    self.assertEqual(first, second)
                    self.assertEqual(len(first), commit_count)
                    self._assert_valid_dates(first, duration_days)

    def _plan(
        self,
        scenario,
        contributor_count=4,
        commit_count=40,
        duration_days=30,
    ):
        return get_scenario(scenario)(
            contributors=build_contributors(contributor_count, "scenario-plan"),
            commit_count=commit_count,
            duration_days=duration_days,
            start_date=START_DATE,
            seed=42,
        )

    def _distribution(self, plan):
        counts = Counter(item.contributor.name for item in plan)
        return [counts[name] for name in sorted(counts)]

    def _assert_valid_dates(self, plan, duration_days):
        end_date = START_DATE + timedelta(days=duration_days - 1)
        self.assertTrue(
            all(
                START_DATE <= item.committed_at.date() <= end_date
                for item in plan
            )
        )

    def _assert_spans_period(self, plan, duration_days):
        self.assertEqual(plan[0].committed_at.date(), START_DATE)
        self.assertEqual(
            plan[-1].committed_at.date(),
            START_DATE + timedelta(days=duration_days - 1),
        )


if __name__ == "__main__":
    unittest.main()
