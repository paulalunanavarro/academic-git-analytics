from io import StringIO
import os
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.repositories.models import (
    Issue,
    IssueComment,
    PullRequest,
    PullRequestComment,
    PullRequestReview,
    PullRequestReviewComment,
)
from apps.repositories.services import RepositorySyncService
from apps.subjects.models import Subject
from apps.users.models import User

from .client import (
    GitHubClient,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubStatisticResponse,
)
from .services import GitHubRepositoryService
from .test_issues import issue_comment_payload, issue_payload
from .tests import api_response


def pull_request_payload(
    *,
    github_id=602,
    number=2,
    state="open",
    draft=False,
    merged=False,
):
    closed_at = "2026-03-05T12:00:00Z" if state == "closed" else None
    merged_at = "2026-03-05T11:00:00Z" if merged else None
    return {
        "id": github_id,
        "node_id": f"PR_{github_id}",
        "number": number,
        "title": "Add collaborative search",
        "body": "Implements the search workflow.",
        "state": state,
        "locked": False,
        "draft": draft,
        "merged": merged,
        "mergeable": True if state == "open" else None,
        "mergeable_state": "clean" if state == "open" else "unknown",
        "rebaseable": True if state == "open" else None,
        "user": {"login": "student-a", "id": 201, "type": "User"},
        "author_association": "CONTRIBUTOR",
        "merged_by": (
            {"login": "maintainer", "id": 299, "type": "User"}
            if merged
            else None
        ),
        "merge_commit_sha": "f" * 40 if merged else None,
        "head": {
            "ref": "feature/search",
            "sha": "a" * 40,
            "repo": {"full_name": "owner/repo"},
        },
        "base": {
            "ref": "main",
            "sha": "b" * 40,
            "repo": {"full_name": "owner/repo"},
        },
        "commits": 3,
        "additions": 120,
        "deletions": 25,
        "changed_files": 6,
        "comments": 1,
        "review_comments": 1,
        "labels": [{"name": "feature", "color": "0052cc"}],
        "assignees": [{"login": "student-a", "id": 201}],
        "requested_reviewers": [{"login": "student-b", "id": 202}],
        "requested_teams": [{"name": "reviewers", "id": 301}],
        "milestone": {"number": 1, "title": "Iteration 1"},
        "html_url": f"https://github.com/owner/repo/pull/{number}",
        "diff_url": f"https://github.com/owner/repo/pull/{number}.diff",
        "patch_url": f"https://github.com/owner/repo/pull/{number}.patch",
        "created_at": "2026-03-01T09:00:00Z",
        "updated_at": "2026-03-04T10:00:00Z",
        "closed_at": closed_at,
        "merged_at": merged_at,
    }


def review_payload(*, github_id=801, login="student-b", state="APPROVED"):
    return {
        "id": github_id,
        "node_id": f"REVIEW_{github_id}",
        "user": {"login": login, "id": github_id + 1000, "type": "User"},
        "author_association": "CONTRIBUTOR",
        "body": f"Review from {login}",
        "state": state,
        "commit_id": "a" * 40,
        "submitted_at": "2026-03-03T10:00:00Z",
        "html_url": f"https://github.com/owner/repo/pull/2#pullrequestreview-{github_id}",
    }


def review_comment_payload(
    *, github_id=901, review_github_id=801, login="student-b"
):
    return {
        "id": github_id,
        "node_id": f"REVIEW_COMMENT_{github_id}",
        "pull_request_review_id": review_github_id,
        "body": "Please extract this helper.",
        "user": {"login": login, "id": 202, "type": "User"},
        "author_association": "CONTRIBUTOR",
        "commit_id": "a" * 40,
        "original_commit_id": "c" * 40,
        "path": "catalog/views.py",
        "diff_hunk": "@@ -1,2 +1,4 @@",
        "position": 4,
        "original_position": 2,
        "line": 12,
        "original_line": 10,
        "side": "RIGHT",
        "start_line": 10,
        "original_start_line": 8,
        "start_side": "RIGHT",
        "in_reply_to_id": None,
        "subject_type": "line",
        "reactions": {"total_count": 1, "+1": 1},
        "html_url": f"https://github.com/owner/repo/pull/2#discussion-{github_id}",
        "created_at": "2026-03-03T10:05:00Z",
        "updated_at": "2026-03-03T10:05:00Z",
    }


class GitHubPullRequestClientTests(SimpleTestCase):
    def test_pull_requests_use_state_all_and_follow_pagination(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                [{"number": 1}],
                links={"next": {"url": "https://api.github.com/pulls?page=2"}},
            ),
            api_response(200, [{"number": 2}]),
        ]

        pulls = list(
            GitHubClient(None, session=session).iter_pull_requests("owner", "repo")
        )

        self.assertEqual([pull["number"] for pull in pulls], [1, 2])
        self.assertEqual(
            session.get.call_args_list[0].kwargs["params"],
            {"per_page": 100, "state": "all"},
        )
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_gets_pull_request_detail(self):
        session = Mock()
        session.get.return_value = api_response(200, {"number": 7})

        detail = GitHubClient(None, session=session).get_pull_request(
            "owner", "repo", 7
        )

        self.assertEqual(detail["number"], 7)
        self.assertTrue(session.get.call_args.args[0].endswith("/pulls/7"))

    def test_reviews_and_review_comments_are_paginated_separately(self):
        for method_name, suffix in (
            ("iter_pull_request_reviews", "/pulls/3/reviews"),
            ("iter_pull_request_review_comments", "/pulls/3/comments"),
        ):
            with self.subTest(method=method_name):
                session = Mock()
                session.get.side_effect = [
                    api_response(
                        200,
                        [{"id": 1}],
                        links={"next": {"url": "https://api.github.com/page-2"}},
                    ),
                    api_response(200, [{"id": 2}]),
                ]
                client = GitHubClient(None, session=session)

                values = list(getattr(client, method_name)("owner", "repo", 3))

                self.assertEqual([value["id"] for value in values], [1, 2])
                self.assertIn(suffix, session.get.call_args_list[0].args[0])

    def test_repository_without_pull_requests_is_supported(self):
        session = Mock()
        session.get.return_value = api_response(200, [])

        self.assertEqual(
            list(
                GitHubClient(None, session=session).iter_pull_requests(
                    "owner", "repo"
                )
            ),
            [],
        )

    def test_pull_request_api_errors_use_existing_error_mapping(self):
        session = Mock()
        session.get.return_value = api_response(
            403, {"message": "Pull requests are not accessible"}
        )

        with self.assertRaisesRegex(
            GitHubPermissionError, "Pull requests are not accessible"
        ):
            list(
                GitHubClient(None, session=session).iter_pull_requests(
                    "owner", "repo"
                )
            )


class PullRequestGitHubClient:
    def __init__(
        self,
        *,
        issues=(),
        conversation_comments=(),
        pull_requests=(),
        reviews=None,
        review_comments=None,
    ):
        self.issues = tuple(issues)
        self.conversation_comments = tuple(conversation_comments)
        self.pull_requests = {item["number"]: item for item in pull_requests}
        self.reviews = reviews or {}
        self.review_comments = review_comments or {}
        self.conversation_calls = 0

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
        raise GitHubNotFoundError("File not found")

    def iter_contributors(self, owner, repository):
        return iter(())

    def iter_commits(self, owner, repository):
        return iter(())

    def iter_issues(self, owner, repository):
        return iter(self.issues)

    def iter_issue_comments(self, owner, repository):
        self.conversation_calls += 1
        return iter(self.conversation_comments)

    def iter_pull_requests(self, owner, repository):
        return iter(
            {"number": number} for number in self.pull_requests
        )

    def get_pull_request(self, owner, repository, pull_number):
        return self.pull_requests[pull_number]

    def iter_pull_request_reviews(self, owner, repository, pull_number):
        return iter(self.reviews.get(pull_number, ()))

    def iter_pull_request_review_comments(
        self, owner, repository, pull_number
    ):
        return iter(self.review_comments.get(pull_number, ()))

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


class GitHubPullRequestNormalizationTests(SimpleTestCase):
    def test_open_closed_merged_and_draft_states_are_preserved(self):
        payloads = (
            pull_request_payload(number=2),
            pull_request_payload(number=3, github_id=603, draft=True),
            pull_request_payload(number=4, github_id=604, state="closed"),
            pull_request_payload(
                number=5, github_id=605, state="closed", merged=True
            ),
        )

        snapshot = GitHubRepositoryService(
            PullRequestGitHubClient(pull_requests=payloads)
        ).fetch("owner", "repo")

        by_number = {pull.number: pull for pull in snapshot.pull_requests}
        self.assertEqual(by_number[2].state, "open")
        self.assertTrue(by_number[3].draft)
        self.assertEqual(by_number[4].state, "closed")
        self.assertFalse(by_number[4].merged)
        self.assertTrue(by_number[5].merged)
        self.assertIsNotNone(by_number[5].github_merged_at)

    def test_nullable_pull_request_and_comment_fields_remain_null(self):
        pull = pull_request_payload()
        pull.update(
            node_id=None,
            body=None,
            mergeable=None,
            rebaseable=None,
            merged_by=None,
            merge_commit_sha=None,
            milestone=None,
            diff_url=None,
            patch_url=None,
        )
        comment = review_comment_payload(review_github_id=None)
        comment.update(
            node_id=None,
            body=None,
            user=None,
            commit_id=None,
            original_commit_id=None,
            path=None,
            diff_hunk=None,
            position=None,
            original_position=None,
            line=None,
            original_line=None,
            side=None,
            start_line=None,
            original_start_line=None,
            start_side=None,
            subject_type=None,
            reactions=None,
        )

        snapshot = GitHubRepositoryService(
            PullRequestGitHubClient(
                pull_requests=[pull], review_comments={2: [comment]}
            )
        ).fetch("owner", "repo")

        self.assertIsNone(snapshot.pull_requests[0].body)
        self.assertIsNone(snapshot.pull_requests[0].mergeable)
        review_comment = snapshot.pull_request_review_comments[0]
        self.assertIsNone(review_comment.review_github_id)
        self.assertIsNone(review_comment.line)
        self.assertIsNone(review_comment.path)
        self.assertIsNone(review_comment.author_login)


class PullRequestSeparationAndReviewTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Collaborative Development",
            code="PR-PIPELINE",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Pull request pipeline",
            academic_year="2026-2027",
        )

    def test_critical_issue_and_pull_request_comments_remain_separate(self):
        pull_as_issue = {
            **issue_payload(github_id=502, number=2, title="Pull request"),
            "pull_request": {"url": "https://api.github.com/pulls/2"},
        }
        issue_comment = issue_comment_payload(github_id=701, issue_number=1)
        pull_comment = issue_comment_payload(github_id=702, issue_number=2)
        client = PullRequestGitHubClient(
            issues=[issue_payload(number=1), pull_as_issue],
            conversation_comments=[issue_comment, pull_comment],
            pull_requests=[pull_request_payload()],
        )

        snapshot = GitHubRepositoryService(client).fetch("owner", "repo")
        RepositorySyncService().persist(self.project, snapshot)

        self.assertEqual(client.conversation_calls, 1)
        self.assertTrue(Issue.objects.filter(number=1).exists())
        self.assertFalse(Issue.objects.filter(number=2).exists())
        self.assertEqual(IssueComment.objects.get().github_id, 701)
        self.assertEqual(PullRequest.objects.get().number, 2)
        self.assertEqual(PullRequestComment.objects.get().github_id, 702)

    def test_reviews_and_code_comments_keep_independent_github_identities(self):
        client = PullRequestGitHubClient(
            pull_requests=[pull_request_payload()],
            reviews={
                2: [
                    review_payload(),
                    review_payload(
                        github_id=802,
                        login="student-c",
                        state="CHANGES_REQUESTED",
                    ),
                ]
            },
            review_comments={2: [review_comment_payload()]},
        )

        snapshot = GitHubRepositoryService(client).fetch("owner", "repo")
        RepositorySyncService().persist(self.project, snapshot)

        pull_request = PullRequest.objects.get()
        self.assertEqual(pull_request.author_login, "student-a")
        self.assertEqual(
            set(PullRequestReview.objects.values_list("state", flat=True)),
            {"APPROVED", "CHANGES_REQUESTED"},
        )
        review_comment = PullRequestReviewComment.objects.get()
        self.assertEqual(review_comment.author_login, "student-b")
        self.assertEqual(review_comment.review.author_login, "student-b")
        self.assertFalse(
            User.objects.filter(
                username__in=["student-a", "student-b", "student-c"]
            ).exists()
        )

    def test_sync_command_reports_idempotent_pull_request_counters(self):
        client = PullRequestGitHubClient(
            pull_requests=[pull_request_payload()],
            conversation_comments=[
                issue_comment_payload(github_id=702, issue_number=2)
            ],
            reviews={2: [review_payload()]},
            review_comments={2: [review_comment_payload()]},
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

        self.assertIn("Pull Requests creados: 1", first_output.getvalue())
        self.assertIn("Reviews creadas: 1", first_output.getvalue())
        self.assertIn("Pull Requests creados: 0", second_output.getvalue())
        self.assertIn("Pull Requests actualizados: 1", second_output.getvalue())
        self.assertIn("Comentarios de PR creados: 0", second_output.getvalue())
        self.assertIn("Reviews creadas: 0", second_output.getvalue())
        self.assertIn(
            "Comentarios de review creados: 0", second_output.getvalue()
        )
