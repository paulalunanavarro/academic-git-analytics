from io import StringIO
import os
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject

from .client import (
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubClient,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubRateLimitError,
    GitHubStatisticResponse,
)
from .services import GitHubRepositoryService
from .test_actions import ActionsGitHubClient
from .test_branches import branch_payload
from .tests import api_response


COMMIT_ACTIVITY = [
    {"week": 1772323200, "total": 3, "days": [0, 1, 0, 2, 0, 0, 0]}
]
CODE_FREQUENCY = [[1772323200, 25, -7]]
CONTRIBUTOR_ACTIVITY = [
    {
        "author": {"login": "alice", "id": 1, "type": "User"},
        "total": 2,
        "weeks": [{"w": 1772323200, "a": 25, "d": 7, "c": 2}],
    }
]
PARTICIPATION = {"all": [0, 3], "owner": [0, 1]}
PUNCH_CARD = [[0, 8, 1], [2, 14, 2]]


def statistic_response(
    payload,
    *,
    state="available",
    http_status=200,
    detail=None,
):
    return GitHubStatisticResponse(state, payload, http_status, detail)


class StatisticsGitHubClient(ActionsGitHubClient):
    def __init__(self, *, responses=None, branches=()):
        super().__init__()
        self.branches = tuple(branches)
        self.responses = {
            "commit_activity": statistic_response(COMMIT_ACTIVITY),
            "code_frequency": statistic_response(CODE_FREQUENCY),
            "contributor_activity": statistic_response(CONTRIBUTOR_ACTIVITY),
            "participation": statistic_response(PARTICIPATION),
            "punch_card": statistic_response(PUNCH_CARD),
            **(responses or {}),
        }

    def get_commit_activity(self, owner, repository):
        return self.responses["commit_activity"]

    def get_code_frequency(self, owner, repository):
        return self.responses["code_frequency"]

    def get_contributor_activity(self, owner, repository):
        return self.responses["contributor_activity"]

    def get_participation(self, owner, repository):
        return self.responses["participation"]

    def get_punch_card(self, owner, repository):
        return self.responses["punch_card"]


class GitHubStatisticsClientTests(SimpleTestCase):
    def test_five_statistics_endpoints_return_200_payloads(self):
        cases = (
            ("get_commit_activity", "commit_activity", COMMIT_ACTIVITY),
            ("get_code_frequency", "code_frequency", CODE_FREQUENCY),
            ("get_contributor_activity", "contributors", CONTRIBUTOR_ACTIVITY),
            ("get_participation", "participation", PARTICIPATION),
            ("get_punch_card", "punch_card", PUNCH_CARD),
        )
        for method_name, path, payload in cases:
            with self.subTest(endpoint=path):
                session = Mock()
                session.get.return_value = api_response(200, payload)
                client = GitHubClient(None, session=session, sleeper=Mock())

                result = getattr(client, method_name)("owner", "repo")

                self.assertEqual(result.state, "available")
                self.assertEqual(result.payload, payload)
                self.assertTrue(
                    session.get.call_args.args[0].endswith(f"/stats/{path}")
                )

    def test_202_is_retried_with_a_small_bounded_limit(self):
        session = Mock()
        session.get.side_effect = [
            api_response(202, {}),
            api_response(202, {}),
            api_response(202, {}),
        ]
        sleeper = Mock()
        client = GitHubClient(
            None,
            session=session,
            statistics_attempts=3,
            statistics_retry_delay=0.25,
            sleeper=sleeper,
        )

        result = client.get_commit_activity("owner", "repo")

        self.assertEqual(result.state, "pending")
        self.assertEqual(result.http_status, 202)
        self.assertIsNone(result.payload)
        self.assertEqual(session.get.call_count, 3)
        self.assertEqual(sleeper.call_count, 2)
        sleeper.assert_called_with(0.25)

    def test_202_followed_by_200_returns_the_computed_statistic(self):
        session = Mock()
        session.get.side_effect = [
            api_response(202, {}),
            api_response(200, COMMIT_ACTIVITY),
        ]

        result = GitHubClient(
            None,
            session=session,
            sleeper=Mock(),
        ).get_commit_activity("owner", "repo")

        self.assertEqual(result.state, "available")
        self.assertEqual(result.payload, COMMIT_ACTIVITY)
        self.assertEqual(session.get.call_count, 2)

    def test_204_returns_endpoint_specific_empty_data(self):
        cases = (
            ("get_commit_activity", []),
            ("get_code_frequency", []),
            ("get_contributor_activity", []),
            ("get_participation", {"all": [], "owner": []}),
            ("get_punch_card", []),
        )
        for method_name, expected in cases:
            with self.subTest(method=method_name):
                session = Mock()
                session.get.return_value = api_response(204, None)

                result = getattr(
                    GitHubClient(None, session=session, sleeper=Mock()),
                    method_name,
                )("owner", "repo")

                self.assertEqual(result.state, "empty")
                self.assertEqual(result.payload, expected)
                self.assertEqual(result.http_status, 204)

    def test_code_frequency_422_is_unavailable_without_false_data(self):
        session = Mock()
        session.get.return_value = api_response(
            422,
            {"message": "Repository contains more than 10,000 commits"},
        )

        result = GitHubClient(
            None,
            session=session,
            sleeper=Mock(),
        ).get_code_frequency("owner", "repo")

        self.assertEqual(result.state, "unavailable")
        self.assertEqual(result.http_status, 422)
        self.assertIsNone(result.payload)
        self.assertIn("10,000", result.detail)

    def test_422_on_other_statistics_keeps_normal_error_handling(self):
        session = Mock()
        session.get.return_value = api_response(422, {"message": "Invalid"})

        with self.assertRaises(GitHubAPIError):
            GitHubClient(
                None,
                session=session,
                sleeper=Mock(),
            ).get_commit_activity("owner", "repo")

    def test_statistics_reuse_auth_permission_not_found_and_rate_errors(self):
        cases = (
            (401, {}, GitHubAuthenticationError),
            (403, {}, GitHubPermissionError),
            (404, {}, GitHubNotFoundError),
            (403, {"X-RateLimit-Remaining": "0"}, GitHubRateLimitError),
        )
        for status_code, headers, exception_class in cases:
            with self.subTest(status=status_code):
                session = Mock()
                session.get.return_value = api_response(
                    status_code,
                    {"message": "Statistics request rejected"},
                    headers=headers,
                )
                with self.assertRaises(exception_class):
                    GitHubClient(
                        None,
                        session=session,
                        sleeper=Mock(),
                    ).get_punch_card("owner", "repo")


class GitHubStatisticsNormalizationTests(SimpleTestCase):
    def test_preserves_all_official_payloads_without_derived_calculations(self):
        snapshot = GitHubRepositoryService(
            StatisticsGitHubClient(
                branches=[branch_payload(name="main", head_sha="b" * 40)]
            )
        ).fetch("owner", "repo")
        statistics = snapshot.repository_statistics

        self.assertEqual(statistics.commit_activity.payload, COMMIT_ACTIVITY)
        self.assertEqual(statistics.code_frequency.payload, CODE_FREQUENCY)
        self.assertEqual(CODE_FREQUENCY[0][2], -7)
        self.assertEqual(
            statistics.contributor_activity.payload,
            CONTRIBUTOR_ACTIVITY,
        )
        self.assertEqual(statistics.participation.payload, PARTICIPATION)
        self.assertEqual(statistics.punch_card.payload, PUNCH_CARD)
        self.assertEqual(statistics.source_default_branch_sha, "b" * 40)

    def test_empty_200_payloads_are_valid_official_data(self):
        responses = {
            "commit_activity": statistic_response([]),
            "code_frequency": statistic_response([]),
            "contributor_activity": statistic_response([]),
            "participation": statistic_response({"all": [], "owner": []}),
            "punch_card": statistic_response([]),
        }

        statistics = GitHubRepositoryService(
            StatisticsGitHubClient(responses=responses)
        ).fetch("owner", "repo").repository_statistics

        self.assertEqual(statistics.commit_activity.payload, [])
        self.assertEqual(statistics.participation.payload["all"], [])


class GitHubStatisticsSyncCommandTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Repository statistics",
            code="STATISTICS-COMMAND",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Statistics command",
            academic_year="2026-2027",
        )

    def test_command_reports_updated_pending_unavailable_and_empty_blocks(self):
        responses = {
            "contributor_activity": statistic_response(
                None,
                state="pending",
                http_status=202,
            ),
            "code_frequency": statistic_response(
                None,
                state="unavailable",
                http_status=422,
                detail="Repository contains more than 10,000 commits",
            ),
            "punch_card": statistic_response(
                [],
                state="empty",
                http_status=204,
            ),
        }
        client = StatisticsGitHubClient(responses=responses)
        output = StringIO()

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}),
            patch(
                "apps.github_api.management.commands."
                "sync_github_repository.GitHubClient",
                return_value=client,
            ),
        ):
            call_command(
                "sync_github_repository",
                "owner",
                "repo",
                project=self.project.pk,
                stdout=output,
            )

        value = output.getvalue()
        self.assertIn("Commit activity: updated", value)
        self.assertIn("Code frequency: unavailable (GitHub 422", value)
        self.assertIn("Contributor activity: pending (GitHub 202", value)
        self.assertIn("Punch card: updated (GitHub 204", value)
