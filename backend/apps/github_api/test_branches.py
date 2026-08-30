from io import StringIO
import os
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.repositories.models import Branch
from apps.subjects.models import Subject

from .client import (
    GitHubAuthenticationError,
    GitHubClient,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubRateLimitError,
    GitHubStatisticResponse,
)
from .services import GitHubRepositoryService
from .tests import api_response


def branch_payload(
    *,
    name="main",
    head_sha="a" * 40,
    protected=False,
    protection=None,
    protection_url=None,
):
    return {
        "name": name,
        "commit": {
            "sha": head_sha,
            "url": f"https://api.github.com/repos/owner/repo/commits/{head_sha}",
        },
        "protected": protected,
        "protection": protection,
        "protection_url": protection_url,
    }


class GitHubBranchClientTests(SimpleTestCase):
    def test_lists_one_branch_with_per_page_100(self):
        session = Mock()
        session.get.return_value = api_response(200, [branch_payload()])

        branches = list(
            GitHubClient(None, session=session).iter_branches("owner", "repo")
        )

        self.assertEqual([branch["name"] for branch in branches], ["main"])
        self.assertEqual(
            session.get.call_args.kwargs["params"],
            {"per_page": 100},
        )
        self.assertTrue(session.get.call_args.args[0].endswith("/branches"))

    def test_many_branches_follow_all_pages(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                [branch_payload(name="main")],
                links={"next": {"url": "https://api.github.com/branches?page=2"}},
            ),
            api_response(200, [branch_payload(name="feature/login")]),
        ]

        branches = list(
            GitHubClient(None, session=session).iter_branches("owner", "repo")
        )

        self.assertEqual(
            [branch["name"] for branch in branches],
            ["main", "feature/login"],
        )
        self.assertEqual(session.get.call_count, 2)
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_repository_without_branches_returns_empty_sequence(self):
        session = Mock()
        session.get.return_value = api_response(200, [])

        self.assertEqual(
            list(
                GitHubClient(None, session=session).iter_branches(
                    "owner", "repo"
                )
            ),
            [],
        )

    def test_branch_endpoint_reuses_all_specific_error_types(self):
        cases = (
            (401, {}, GitHubAuthenticationError),
            (403, {}, GitHubPermissionError),
            (404, {}, GitHubNotFoundError),
            (403, {"X-RateLimit-Remaining": "0"}, GitHubRateLimitError),
        )

        for status_code, headers, exception_class in cases:
            with self.subTest(status=status_code, exception=exception_class):
                session = Mock()
                session.get.return_value = api_response(
                    status_code,
                    {"message": "Branch request rejected"},
                    headers=headers,
                )

                with self.assertRaises(exception_class):
                    list(
                        GitHubClient(None, session=session).iter_branches(
                            "owner", "repo"
                        )
                    )


class BranchGitHubClient:
    def __init__(self, branches=(), *, default_branch="main"):
        self.branches = tuple(branches)
        self.default_branch = default_branch

    def get_repository(self, owner, repository):
        return {
            "id": 123,
            "name": repository,
            "owner": {"login": owner},
            "html_url": f"https://github.com/{owner}/{repository}",
            "default_branch": self.default_branch,
            "created_at": "2026-03-01T08:00:00Z",
            "updated_at": "2026-03-02T08:00:00Z",
        }

    def get_repository_file(self, owner, repository, path, ref=None):
        raise GitHubNotFoundError("File not found")

    def iter_contributors(self, owner, repository):
        return iter(())

    def iter_commits(self, owner, repository):
        return iter(())

    def iter_issues(self, owner, repository):
        return iter(())

    def iter_issue_comments(self, owner, repository):
        return iter(())

    def iter_pull_requests(self, owner, repository):
        return iter(())

    def iter_branches(self, owner, repository):
        return iter(self.branches)

    def iter_workflows(self, owner, repository):
        return iter(())

    def iter_workflow_runs(self, owner, repository):
        return iter(())

    def iter_workflow_jobs(self, owner, repository, run_id):
        return iter(())

    def iter_workflow_artifacts(self, owner, repository):
        return iter(())

    def get_commit_activity(self, owner, repository):
        return GitHubStatisticResponse("available", [], 200)

    def get_code_frequency(self, owner, repository):
        return GitHubStatisticResponse("available", [], 200)

    def get_contributor_activity(self, owner, repository):
        return GitHubStatisticResponse("available", [], 200)

    def get_participation(self, owner, repository):
        return GitHubStatisticResponse(
            "available", {"all": [], "owner": []}, 200
        )

    def get_punch_card(self, owner, repository):
        return GitHubStatisticResponse("available", [], 200)


class GitHubBranchNormalizationTests(SimpleTestCase):
    def test_preserves_protected_unprotected_slash_and_protection_data(self):
        client = BranchGitHubClient(
            [
                branch_payload(
                    protected=True,
                    protection={"required_status_checks": {"contexts": ["ci"]}},
                    protection_url="https://api.github.com/repos/owner/repo/branches/main/protection",
                ),
                branch_payload(name="feature/login", head_sha="b" * 40),
            ]
        )

        snapshot = GitHubRepositoryService(client).fetch("owner", "repo")

        main, feature = snapshot.branches
        self.assertTrue(main.protected)
        self.assertEqual(
            main.protection["required_status_checks"]["contexts"], ["ci"]
        )
        self.assertEqual(feature.name, "feature/login")
        self.assertFalse(feature.protected)
        self.assertIsNone(feature.protection)

    def test_nullable_optional_fields_remain_null(self):
        payload = branch_payload()
        payload["commit"]["url"] = None

        branch = GitHubRepositoryService(
            BranchGitHubClient([payload])
        ).fetch("owner", "repo").branches[0]

        self.assertIsNone(branch.head_commit_url)
        self.assertIsNone(branch.protection)
        self.assertIsNone(branch.protection_url)


class BranchSyncCommandTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Branching Strategies",
            code="BRANCH-COMMAND",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Branch command",
            academic_year="2026-2027",
        )

    def test_command_reports_idempotent_branch_counters(self):
        client = BranchGitHubClient(
            [branch_payload(), branch_payload(name="develop", head_sha="b" * 40)]
        )
        first_output = StringIO()
        second_output = StringIO()
        command_path = (
            "apps.github_api.management.commands."
            "sync_github_repository.GitHubClient"
        )

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}),
            patch(command_path, return_value=client),
        ):
            for output in (first_output, second_output):
                call_command(
                    "sync_github_repository",
                    "owner",
                    "repo",
                    project=self.project.pk,
                    stdout=output,
                )

        self.assertEqual(Branch.objects.count(), 2)
        self.assertIn("Branches obtenidas: 2", first_output.getvalue())
        self.assertIn("Branches creadas: 2", first_output.getvalue())
        self.assertIn("Branches creadas: 0", second_output.getvalue())
        self.assertIn("Branches actualizadas: 2", second_output.getvalue())
