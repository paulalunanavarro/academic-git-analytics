from datetime import datetime, timezone

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.github_api.services import GitHubRepositoryService
from apps.github_api.test_issues import issue_comment_payload
from apps.github_api.test_pull_requests import (
    PullRequestGitHubClient,
    pull_request_payload,
    review_comment_payload,
    review_payload,
)
from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import (
    PullRequest,
    PullRequestComment,
    PullRequestReview,
    PullRequestReviewComment,
    Repository,
)
from .services import RepositorySyncService


class PullRequestSyncServiceTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Code Review",
            code="PR-SYNC",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Pull request synchronization",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()

    def test_initial_sync_persists_pr_json_counts_and_all_child_types(self):
        result = self.service.persist(self.project, self.snapshot())

        self.assertEqual(result.pull_requests_created, 1)
        self.assertEqual(result.pull_request_comments_created, 1)
        self.assertEqual(result.pull_request_reviews_created, 2)
        self.assertEqual(result.pull_request_review_comments_created, 1)
        pull_request = PullRequest.objects.get()
        self.assertEqual(pull_request.state, "open")
        self.assertFalse(pull_request.draft)
        self.assertFalse(pull_request.merged)
        self.assertEqual(pull_request.additions, 120)
        self.assertEqual(pull_request.deletions, 25)
        self.assertEqual(pull_request.changed_files, 6)
        self.assertEqual(pull_request.labels[0]["name"], "feature")
        self.assertEqual(pull_request.assignees[0]["login"], "student-a")
        self.assertEqual(
            pull_request.requested_reviewers[0]["login"], "student-b"
        )
        self.assertEqual(pull_request.requested_teams[0]["name"], "reviewers")
        self.assertEqual(pull_request.milestone["title"], "Iteration 1")
        self.assertEqual(
            pull_request.github_created_at,
            datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(pull_request.conversation_comments.count(), 1)
        self.assertEqual(pull_request.reviews.count(), 2)
        review_comment = pull_request.review_comments.get()
        self.assertEqual(review_comment.diff_hunk, "@@ -1,2 +1,4 @@")
        self.assertEqual(review_comment.path, "catalog/views.py")
        self.assertEqual(review_comment.line, 12)
        self.assertEqual(review_comment.review.github_id, 801)

    def test_second_sync_updates_every_entity_without_duplicates(self):
        self.service.persist(self.project, self.snapshot())
        changed_pull = pull_request_payload(state="closed", merged=True)
        changed_pull.update(
            title="Merged collaborative search",
            body="Updated description.",
            labels=[{"name": "merged"}],
            assignees=[],
            requested_reviewers=[],
            draft=False,
            additions=140,
            deletions=30,
            changed_files=7,
        )
        changed_conversation = issue_comment_payload(
            github_id=702, issue_number=2, body="Edited conversation comment"
        )
        changed_review = review_payload(state="DISMISSED")
        changed_review_comment = review_comment_payload()
        changed_review_comment.update(body="Edited code comment", line=None)
        client = PullRequestGitHubClient(
            pull_requests=[changed_pull],
            conversation_comments=[changed_conversation],
            reviews={
                2: [
                    changed_review,
                    review_payload(
                        github_id=802,
                        login="student-c",
                        state="CHANGES_REQUESTED",
                    ),
                ]
            },
            review_comments={2: [changed_review_comment]},
        )

        result = self.service.persist(
            self.project,
            GitHubRepositoryService(client).fetch("owner", "repo"),
        )

        self.assertEqual(result.pull_requests_created, 0)
        self.assertEqual(result.pull_requests_updated, 1)
        self.assertEqual(result.pull_request_comments_created, 0)
        self.assertEqual(result.pull_request_comments_updated, 1)
        self.assertEqual(result.pull_request_reviews_created, 0)
        self.assertEqual(result.pull_request_reviews_updated, 2)
        self.assertEqual(result.pull_request_review_comments_created, 0)
        self.assertEqual(result.pull_request_review_comments_updated, 1)
        self.assertEqual(PullRequest.objects.count(), 1)
        self.assertEqual(PullRequestComment.objects.count(), 1)
        self.assertEqual(PullRequestReview.objects.count(), 2)
        self.assertEqual(PullRequestReviewComment.objects.count(), 1)
        pull_request = PullRequest.objects.get()
        self.assertEqual(pull_request.title, "Merged collaborative search")
        self.assertEqual(pull_request.state, "closed")
        self.assertTrue(pull_request.merged)
        self.assertIsNotNone(pull_request.github_merged_at)
        self.assertEqual(pull_request.labels, [{"name": "merged"}])
        self.assertEqual(PullRequestComment.objects.get().body, "Edited conversation comment")
        self.assertEqual(
            PullRequestReview.objects.get(github_id=801).state,
            "DISMISSED",
        )
        review_comment = PullRequestReviewComment.objects.get()
        self.assertEqual(review_comment.body, "Edited code comment")
        self.assertIsNone(review_comment.line)

    def test_zero_pr_and_remote_omission_are_supported_without_deletion(self):
        first = self.service.persist(self.project, self.snapshot())
        second = self.service.persist(
            self.project,
            GitHubRepositoryService(PullRequestGitHubClient()).fetch(
                "owner", "repo"
            ),
        )

        self.assertEqual(first.pull_requests_created, 1)
        self.assertEqual(second.pull_requests_created, 0)
        self.assertEqual(second.pull_request_reviews_created, 0)
        self.assertEqual(PullRequest.objects.count(), 1)
        self.assertEqual(PullRequestReview.objects.count(), 2)

    def test_review_comment_keeps_raw_review_id_when_review_is_unavailable(self):
        comment = review_comment_payload(review_github_id=999)
        client = PullRequestGitHubClient(
            pull_requests=[pull_request_payload()],
            review_comments={2: [comment]},
        )

        self.service.persist(
            self.project,
            GitHubRepositoryService(client).fetch("owner", "repo"),
        )

        saved = PullRequestReviewComment.objects.get()
        self.assertEqual(saved.review_github_id, 999)
        self.assertIsNone(saved.review)

    def snapshot(self):
        client = PullRequestGitHubClient(
            pull_requests=[pull_request_payload()],
            conversation_comments=[
                issue_comment_payload(github_id=702, issue_number=2)
            ],
            reviews={
                2: [
                    review_payload(),
                    review_payload(
                        github_id=802,
                        login="student-c",
                        state="COMMENTED",
                    ),
                ]
            },
            review_comments={2: [review_comment_payload()]},
        )
        return GitHubRepositoryService(client).fetch("owner", "repo")


class PullRequestConstraintTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="PR constraints",
            code="PR-CONSTRAINTS",
            academic_year="2026-2027",
        )
        project = Project.objects.create(
            subject=subject,
            title="PR constraints",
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

    def test_pull_request_ids_and_numbers_are_unique_per_repository(self):
        self.create_pull_request()

        for values in (
            {"github_id": 602, "number": 3},
            {"github_id": 603, "number": 2},
        ):
            with self.subTest(values=values):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.create_pull_request(**values)

    def test_each_child_github_id_is_unique_per_pull_request(self):
        pull_request = self.create_pull_request()
        creators = (
            self.create_conversation_comment,
            self.create_review,
            self.create_review_comment,
        )

        for creator in creators:
            with self.subTest(model=creator.__name__):
                creator(pull_request)
                with self.assertRaises(IntegrityError), transaction.atomic():
                    creator(pull_request)

    def test_review_comment_rejects_review_from_another_pull_request(self):
        pull_request = self.create_pull_request()
        other_pull_request = self.create_pull_request(github_id=603, number=3)
        review = self.create_review(other_pull_request)
        comment = self.create_review_comment(pull_request, review=review)

        with self.assertRaises(ValidationError):
            comment.full_clean()

    def create_pull_request(self, github_id=602, number=2):
        return PullRequest.objects.create(
            repository=self.repository,
            github_id=github_id,
            number=number,
            title="Pull request",
            state="open",
            head_ref="feature",
            head_sha="a" * 40,
            base_ref="main",
            base_sha="b" * 40,
            github_url=f"https://github.com/owner/repo/pull/{number}",
            github_created_at=self.recorded_at,
            github_updated_at=self.recorded_at,
        )

    def create_conversation_comment(self, pull_request):
        return PullRequestComment.objects.create(
            pull_request=pull_request,
            github_id=702,
            github_url=f"{pull_request.github_url}#issuecomment-702",
            github_created_at=self.recorded_at,
            github_updated_at=self.recorded_at,
        )

    def create_review(self, pull_request):
        return PullRequestReview.objects.create(
            pull_request=pull_request,
            github_id=801,
            state="APPROVED",
            submitted_at=self.recorded_at,
        )

    def create_review_comment(self, pull_request, review=None):
        return PullRequestReviewComment.objects.create(
            pull_request=pull_request,
            review=review,
            review_github_id=review.github_id if review else None,
            github_id=901,
            diff_hunk="@@ -1 +1 @@",
            path="app.py",
            line=None,
            github_url=f"{pull_request.github_url}#discussion-901",
            github_created_at=self.recorded_at,
            github_updated_at=self.recorded_at,
        )
