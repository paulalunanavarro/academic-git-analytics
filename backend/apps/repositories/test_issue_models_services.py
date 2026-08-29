from dataclasses import replace
from datetime import datetime, timezone

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.github_api.services import (
    GitHubIssueCommentData,
    GitHubIssueData,
    GitHubRepositoryData,
    GitHubRepositorySnapshot,
)
from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import Issue, IssueComment, Repository
from .services import RepositorySyncService


class IssueSyncServiceTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Software Project Management",
            code="SPM-ISSUES",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Issue tracking",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()
        self.created_at = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
        self.updated_at = datetime(2026, 3, 2, 10, 0, tzinfo=timezone.utc)

    def test_initial_sync_stores_multiple_issues_and_comments(self):
        closed_at = datetime(2026, 3, 3, 11, 0, tzinfo=timezone.utc)
        open_issue = self.issue_data()
        closed_issue = self.issue_data(
            github_id=502,
            number=2,
            title="Completed task",
            state=Issue.State.CLOSED,
            state_reason="completed",
            github_closed_at=closed_at,
            comments_count=0,
            milestone=None,
        )
        snapshot = self.snapshot(
            issues=(open_issue, closed_issue),
            comments=(
                self.comment_data(),
                self.comment_data(github_id=702, body="Second comment"),
            ),
        )

        result = self.service.persist(self.project, snapshot)

        self.assertEqual(result.issues_created, 2)
        self.assertEqual(result.issues_updated, 0)
        self.assertEqual(result.issue_comments_created, 2)
        self.assertEqual(Issue.objects.count(), 2)
        self.assertEqual(IssueComment.objects.count(), 2)
        issue = Issue.objects.get(number=1)
        self.assertEqual(issue.state, Issue.State.OPEN)
        self.assertEqual(issue.github_created_at, self.created_at)
        self.assertIsNone(issue.github_closed_at)
        self.assertEqual(issue.labels, open_issue.labels)
        self.assertEqual(issue.assignees, open_issue.assignees)
        self.assertEqual(issue.milestone, open_issue.milestone)
        self.assertEqual(issue.reactions, open_issue.reactions)
        self.assertEqual(issue.comments.count(), 2)
        self.assertIsNotNone(issue.created_at)
        self.assertEqual(
            Issue.objects.get(number=2).github_closed_at,
            closed_at,
        )
        self.assertIsNone(Issue.objects.get(number=2).milestone)

    def test_second_sync_updates_issue_and_comment_without_duplicates(self):
        self.service.persist(
            self.project,
            self.snapshot(
                issues=(self.issue_data(),),
                comments=(self.comment_data(),),
            ),
        )
        closed_at = datetime(2026, 3, 4, 12, 0, tzinfo=timezone.utc)
        changed_issue = replace(
            self.issue_data(),
            title="Updated title",
            body="Updated body",
            state=Issue.State.CLOSED,
            state_reason="completed",
            comments_count=3,
            labels=[{"name": "done"}],
            assignees=[],
            milestone=None,
            reactions={"total_count": 2},
            github_closed_at=closed_at,
        )
        changed_comment = replace(
            self.comment_data(),
            body="Edited comment",
            reactions={"total_count": 1, "+1": 1},
        )

        result = self.service.persist(
            self.project,
            self.snapshot(
                issues=(changed_issue,),
                comments=(changed_comment,),
            ),
        )

        self.assertEqual(result.issues_created, 0)
        self.assertEqual(result.issues_updated, 1)
        self.assertEqual(result.issue_comments_created, 0)
        self.assertEqual(result.issue_comments_updated, 1)
        self.assertEqual(Issue.objects.count(), 1)
        self.assertEqual(IssueComment.objects.count(), 1)
        issue = Issue.objects.get()
        comment = IssueComment.objects.get()
        self.assertEqual(issue.title, "Updated title")
        self.assertEqual(issue.state, Issue.State.CLOSED)
        self.assertEqual(issue.github_closed_at, closed_at)
        self.assertEqual(issue.labels, [{"name": "done"}])
        self.assertEqual(comment.body, "Edited comment")
        self.assertEqual(comment.reactions["+1"], 1)

    def test_issue_without_comments_and_zero_issue_repository_are_supported(self):
        first = self.service.persist(
            self.project,
            self.snapshot(issues=(self.issue_data(),)),
        )
        second_project = Project.objects.create(
            subject=self.project.subject,
            title="No issues",
            academic_year="2026-2027",
        )
        second = self.service.persist(
            second_project,
            self.snapshot(repository_id=124, repository_name="empty-repo"),
        )

        self.assertEqual(first.issue_comments_created, 0)
        self.assertEqual(Issue.objects.get(number=1).comments.count(), 0)
        self.assertEqual(second.issues_created, 0)
        self.assertEqual(second.issue_comments_created, 0)

    def test_remote_omission_does_not_delete_historical_rows(self):
        self.service.persist(
            self.project,
            self.snapshot(
                issues=(self.issue_data(),),
                comments=(self.comment_data(),),
            ),
        )

        self.service.persist(self.project, self.snapshot())

        self.assertEqual(Issue.objects.count(), 1)
        self.assertEqual(IssueComment.objects.count(), 1)

    def snapshot(
        self,
        *,
        repository_id=123,
        repository_name="repo",
        issues=(),
        comments=(),
    ):
        return GitHubRepositorySnapshot(
            repository=GitHubRepositoryData(
                github_id=repository_id,
                name=repository_name,
                owner="owner",
                github_url=f"https://github.com/owner/{repository_name}",
                default_branch="main",
                created_at=self.created_at,
                updated_at=self.updated_at,
            ),
            contributors=(),
            commits=(),
            issues=issues,
            issue_comments=comments,
        )

    def issue_data(self, **overrides):
        values = {
            "github_id": 501,
            "node_id": "ISSUE_501",
            "number": 1,
            "title": "Plan the iteration",
            "body": "Define tasks.",
            "state": Issue.State.OPEN,
            "state_reason": None,
            "locked": False,
            "author_login": "alice",
            "author_github_id": 101,
            "author_type": "User",
            "author_association": "CONTRIBUTOR",
            "comments_count": 2,
            "labels": [{"name": "planning", "color": "0052cc"}],
            "assignees": [{"login": "alice", "id": 101}],
            "milestone": {"number": 1, "title": "Iteration 1"},
            "reactions": {"total_count": 1, "+1": 1},
            "github_url": "https://github.com/owner/repo/issues/1",
            "github_created_at": self.created_at,
            "github_updated_at": self.updated_at,
            "github_closed_at": None,
        }
        values.update(overrides)
        return GitHubIssueData(**values)

    def comment_data(self, **overrides):
        values = {
            "issue_number": 1,
            "github_id": 701,
            "node_id": "COMMENT_701",
            "body": "Agreed.",
            "author_login": "bob",
            "author_github_id": 102,
            "author_type": "User",
            "author_association": "COLLABORATOR",
            "reactions": {"total_count": 0},
            "github_url": "https://github.com/owner/repo/issues/1#issuecomment-701",
            "github_created_at": self.created_at,
            "github_updated_at": self.updated_at,
        }
        values.update(overrides)
        return GitHubIssueCommentData(**values)


class IssueConstraintTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Issue constraints",
            code="ISSUE-CONSTRAINTS",
            academic_year="2026-2027",
        )
        project = Project.objects.create(
            subject=subject,
            title="Issue constraints",
            academic_year="2026-2027",
        )
        self.repository = Repository.objects.create(
            project=project,
            name="repo",
            owner="owner",
            github_id=123,
            github_url="https://github.com/owner/repo",
        )
        self.recorded_at = datetime(2026, 3, 1, tzinfo=timezone.utc)

    def test_issue_ids_and_numbers_are_unique_within_repository(self):
        self.create_issue()

        for values in ({"github_id": 501, "number": 2}, {"github_id": 502, "number": 1}):
            with self.subTest(values=values):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.create_issue(**values)

    def test_comment_id_is_unique_within_issue(self):
        issue = self.create_issue()
        self.create_comment(issue)

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_comment(issue)

    def create_issue(self, github_id=501, number=1):
        return Issue.objects.create(
            repository=self.repository,
            github_id=github_id,
            number=number,
            title="Issue",
            state=Issue.State.OPEN,
            github_url=f"https://github.com/owner/repo/issues/{number}",
            github_created_at=self.recorded_at,
            github_updated_at=self.recorded_at,
        )

    def create_comment(self, issue):
        return IssueComment.objects.create(
            issue=issue,
            github_id=701,
            github_url="https://github.com/owner/repo/issues/1#issuecomment-701",
            github_created_at=self.recorded_at,
            github_updated_at=self.recorded_at,
        )
