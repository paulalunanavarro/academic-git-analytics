from io import StringIO
import os
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.repositories.models import Issue, IssueComment, Repository
from apps.repositories.services import RepositorySyncService
from apps.subjects.models import Subject

from .client import GitHubClient, GitHubPermissionError, GitHubStatisticResponse
from .services import GitHubRepositoryService
from .tests import api_response


def issue_payload(
    *,
    github_id=501,
    number=1,
    state="open",
    title="Plan the iteration",
    body="Define the initial tasks.",
    closed_at=None,
):
    return {
        "id": github_id,
        "node_id": f"ISSUE_{github_id}",
        "number": number,
        "title": title,
        "body": body,
        "state": state,
        "state_reason": "completed" if state == "closed" else None,
        "locked": False,
        "user": {"login": "alice", "id": 101, "type": "User"},
        "author_association": "CONTRIBUTOR",
        "comments": 2,
        "labels": [{"name": "planning", "color": "0052cc"}],
        "assignees": [{"login": "alice", "id": 101}],
        "milestone": {"number": 1, "title": "Iteration 1"},
        "reactions": {"total_count": 1, "+1": 1},
        "html_url": f"https://github.com/owner/repo/issues/{number}",
        "created_at": "2026-03-01T09:00:00Z",
        "updated_at": "2026-03-02T10:00:00Z",
        "closed_at": closed_at,
    }


def issue_comment_payload(*, github_id=701, issue_number=1, body="Agreed."):
    return {
        "id": github_id,
        "node_id": f"COMMENT_{github_id}",
        "issue_url": f"https://api.github.com/repos/owner/repo/issues/{issue_number}",
        "body": body,
        "user": {"login": "bob", "id": 102, "type": "User"},
        "author_association": "COLLABORATOR",
        "reactions": {"total_count": 0},
        "html_url": (
            f"https://github.com/owner/repo/issues/{issue_number}"
            f"#issuecomment-{github_id}"
        ),
        "created_at": "2026-03-01T10:00:00Z",
        "updated_at": "2026-03-01T10:00:00Z",
    }


class GitHubIssueClientTests(SimpleTestCase):
    def test_issues_use_state_all_and_follow_every_page(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                [{"id": 1}],
                links={"next": {"url": "https://api.github.com/issues?page=2"}},
            ),
            api_response(200, [{"id": 2}]),
        ]

        issues = list(GitHubClient(None, session=session).iter_issues("owner", "repo"))

        self.assertEqual([item["id"] for item in issues], [1, 2])
        self.assertEqual(
            session.get.call_args_list[0].kwargs["params"],
            {"per_page": 100, "state": "all"},
        )
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_issue_comments_follow_every_page(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                [{"id": 1}],
                links={"next": {"url": "https://api.github.com/comments?page=2"}},
            ),
            api_response(200, [{"id": 2}]),
        ]

        comments = list(
            GitHubClient(None, session=session).iter_issue_comments("owner", "repo")
        )

        self.assertEqual([item["id"] for item in comments], [1, 2])
        self.assertIn("/repos/owner/repo/issues/comments", session.get.call_args_list[0].args[0])

    def test_zero_issues_returns_an_empty_sequence(self):
        session = Mock()
        session.get.return_value = api_response(200, [])

        self.assertEqual(
            list(GitHubClient(None, session=session).iter_issues("owner", "repo")),
            [],
        )

    def test_issue_permission_error_reuses_client_error_handling(self):
        session = Mock()
        session.get.return_value = api_response(
            403,
            {"message": "Issues are not accessible"},
        )

        with self.assertRaisesRegex(GitHubPermissionError, "Issues are not accessible"):
            list(GitHubClient(None, session=session).iter_issues("owner", "repo"))


class IssuePayloadGitHubClient:
    def __init__(self, issues=(), comments=()):
        self.issues = tuple(issues)
        self.comments = tuple(comments)

    def get_repository(self, owner, repository):
        return {
            "id": 123,
            "name": repository,
            "owner": {"login": owner},
            "html_url": f"https://github.com/{owner}/{repository}",
            "default_branch": "main",
            "created_at": "2026-03-01T08:00:00Z",
            "updated_at": "2026-03-02T08:00:00Z",
        }

    def get_repository_file(self, owner, repository, path, ref=None):
        from .client import GitHubNotFoundError

        raise GitHubNotFoundError("File not found")

    def iter_contributors(self, owner, repository):
        return iter(())

    def iter_commits(self, owner, repository):
        return iter(())

    def iter_issues(self, owner, repository):
        return iter(self.issues)

    def iter_issue_comments(self, owner, repository):
        return iter(self.comments)

    def iter_pull_requests(self, owner, repository):
        return iter(())

    def get_pull_request(self, owner, repository, pull_number):
        raise AssertionError("No pull request detail was expected.")

    def iter_pull_request_reviews(self, owner, repository, pull_number):
        return iter(())

    def iter_pull_request_review_comments(
        self, owner, repository, pull_number
    ):
        return iter(())

    def iter_branches(self, owner, repository):
        return iter(())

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


class GitHubIssueNormalizationTests(SimpleTestCase):
    def test_pull_requests_and_their_comments_are_excluded(self):
        pull_request = {
            **issue_payload(github_id=510, number=10, title="Pull request"),
            "pull_request": {"url": "https://api.github.com/pulls/10"},
        }
        client = IssuePayloadGitHubClient(
            issues=[issue_payload(), pull_request],
            comments=[
                issue_comment_payload(),
                issue_comment_payload(github_id=710, issue_number=10),
            ],
        )

        snapshot = GitHubRepositoryService(client).fetch("owner", "repo")

        self.assertEqual([issue.number for issue in snapshot.issues], [1])
        self.assertEqual(
            [comment.github_id for comment in snapshot.issue_comments],
            [701],
        )

    def test_optional_null_fields_are_preserved(self):
        payload = issue_payload(body=None)
        payload.update(
            node_id=None,
            state_reason=None,
            user=None,
            author_association=None,
            milestone=None,
            reactions=None,
        )
        comment = issue_comment_payload(body=None)
        comment.update(
            node_id=None,
            user=None,
            author_association=None,
            reactions=None,
        )

        snapshot = GitHubRepositoryService(
            IssuePayloadGitHubClient([payload], [comment])
        ).fetch("owner", "repo")

        issue = snapshot.issues[0]
        self.assertIsNone(issue.body)
        self.assertIsNone(issue.node_id)
        self.assertIsNone(issue.author_login)
        self.assertIsNone(issue.author_github_id)
        self.assertIsNone(issue.author_type)
        self.assertIsNone(issue.milestone)
        self.assertIsNone(issue.reactions)
        self.assertIsNone(snapshot.issue_comments[0].body)


class GitHubIssuePipelineTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Issue Planning",
            code="ISSUES-101",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Issue pipeline",
            academic_year="2026-2027",
        )

    def test_critical_pull_request_payload_is_never_persisted(self):
        pull_request = {
            **issue_payload(github_id=510, number=10, title="Pull request"),
            "pull_request": {"url": "https://api.github.com/pulls/10"},
        }
        snapshot = GitHubRepositoryService(
            IssuePayloadGitHubClient(
                [issue_payload(), pull_request],
                [
                    issue_comment_payload(),
                    issue_comment_payload(github_id=710, issue_number=10),
                ],
            )
        ).fetch("owner", "repo")

        RepositorySyncService().persist(self.project, snapshot)

        self.assertTrue(Issue.objects.filter(number=1).exists())
        self.assertFalse(Issue.objects.filter(number=10).exists())
        self.assertEqual(IssueComment.objects.count(), 1)

    def test_command_synchronizes_issues_and_reports_counters(self):
        client = IssuePayloadGitHubClient(
            [issue_payload()],
            [issue_comment_payload()],
        )
        output = StringIO()
        second_output = StringIO()
        command_path = (
            "apps.github_api.management.commands."
            "sync_github_repository.GitHubClient"
        )

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}),
            patch(command_path, return_value=client),
        ):
            call_command(
                "sync_github_repository",
                "owner",
                "repo",
                project=self.project.pk,
                stdout=output,
            )
            call_command(
                "sync_github_repository",
                "owner",
                "repo",
                project=self.project.pk,
                stdout=second_output,
            )

        self.assertEqual(Repository.objects.count(), 1)
        self.assertEqual(Issue.objects.count(), 1)
        self.assertEqual(IssueComment.objects.count(), 1)
        self.assertIn("Issues creadas: 1", output.getvalue())
        self.assertIn("Comentarios de Issues creados: 1", output.getvalue())
        self.assertIn("Issues creadas: 0", second_output.getvalue())
        self.assertIn("Issues actualizadas: 1", second_output.getvalue())
        self.assertIn("Comentarios de Issues creados: 0", second_output.getvalue())
        self.assertIn(
            "Comentarios de Issues actualizados: 1",
            second_output.getvalue(),
        )
