from datetime import datetime, timezone
from unittest.mock import Mock

from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.repositories.models import Commit, Contributor, Repository
from apps.repositories.services import RepositorySyncService
from apps.subjects.models import Subject

from .client import (
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubClient,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubRateLimitError,
)
from .services import (
    GitHubCommitData,
    GitHubContributorData,
    GitHubRepositoryData,
    GitHubRepositoryService,
    GitHubRepositorySnapshot,
)


def api_response(status_code, payload, *, links=None, headers=None, reason=""):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload
    response.links = links or {}
    response.headers = headers or {}
    response.reason = reason
    return response


class GitHubClientTests(SimpleTestCase):
    def test_contributors_request_includes_anonymous_authors(self):
        session = Mock()
        session.get.return_value = api_response(200, [])

        list(GitHubClient(None, session=session).iter_contributors("owner", "repo"))

        self.assertEqual(
            session.get.call_args.kwargs["params"],
            {"per_page": 100, "anon": "1"},
        )

    def test_paginated_commits_follow_next_link(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                [{"sha": "first"}],
                links={"next": {"url": "https://api.github.com/next-page"}},
            ),
            api_response(200, [{"sha": "second"}]),
        ]

        commits = list(GitHubClient(None, session=session).iter_commits("owner", "repo"))

        self.assertEqual([commit["sha"] for commit in commits], ["first", "second"])
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(session.get.call_args_list[0].kwargs["params"], {"per_page": 100})
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_repository_not_found_has_specific_error(self):
        session = Mock()
        session.get.return_value = api_response(404, {"message": "Not Found"})

        with self.assertRaisesRegex(GitHubNotFoundError, "not found"):
            GitHubClient(None, session=session).get_repository("missing", "repo")

    def test_commit_detail_combines_paginated_files(self):
        session = Mock()
        first_page = {
            "sha": "abc123",
            "commit": {"author": {}},
            "files": [{"filename": "one.py"}],
        }
        second_page = {
            "sha": "abc123",
            "commit": {"author": {}},
            "files": [{"filename": "two.py"}],
        }
        session.get.side_effect = [
            api_response(
                200,
                first_page,
                links={"next": {"url": "https://api.github.com/commit-page-2"}},
            ),
            api_response(200, second_page),
        ]

        commit = GitHubClient(None, session=session).get_commit(
            "owner", "repo", "abc123"
        )

        self.assertEqual(
            [file["filename"] for file in commit["files"]],
            ["one.py", "two.py"],
        )

    def test_unexpected_github_error_is_not_hidden(self):
        session = Mock()
        session.get.return_value = api_response(500, {"message": "Server Error"})

        with self.assertRaisesRegex(GitHubAPIError, "HTTP error 500"):
            GitHubClient(None, session=session).get_repository("owner", "repo")

    def test_authentication_permission_and_rate_limit_errors_are_specific(self):
        cases = (
            (401, {}, GitHubAuthenticationError),
            (403, {}, GitHubPermissionError),
            (403, {"X-RateLimit-Remaining": "0"}, GitHubRateLimitError),
        )

        for status_code, headers, exception_class in cases:
            with self.subTest(status_code=status_code, exception=exception_class):
                session = Mock()
                session.get.return_value = api_response(
                    status_code,
                    {"message": "Request rejected"},
                    headers=headers,
                )

                with self.assertRaises(exception_class):
                    GitHubClient(None, session=session).get_repository("owner", "repo")


class FakeGitHubClient:
    def get_repository(self, owner, repository):
        return {
            "id": 123,
            "name": repository,
            "owner": {"login": owner},
            "html_url": f"https://github.com/{owner}/{repository}",
            "default_branch": "main",
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-02T10:00:00Z",
        }

    def iter_contributors(self, owner, repository):
        return iter([{"login": "alice", "avatar_url": "https://example.com/a.png"}])

    def get_user(self, username):
        return {
            "login": username,
            "name": "Alice Example",
            "email": None,
            "avatar_url": "https://example.com/a.png",
        }

    def iter_commits(self, owner, repository):
        return iter([{"sha": "abc123"}])

    def get_commit(self, owner, repository, sha):
        return {
            "sha": sha,
            "author": {"login": "alice"},
            "commit": {
                "message": "Initial commit",
                "author": {
                    "name": "Alice Example",
                    "email": "alice@example.com",
                    "date": "2026-01-02T10:00:00Z",
                },
            },
            "stats": {"additions": 10, "deletions": 2},
            "files": [{"filename": "one.py"}, {"filename": "two.py"}],
        }


class AnonymousGitHubClient(FakeGitHubClient):
    def __init__(self, *, email="student1@example.test"):
        self.email = email

    def iter_contributors(self, owner, repository):
        return iter(
            [
                {
                    "name": "Student 1",
                    "email": self.email,
                    "type": "Anonymous",
                    "contributions": 1,
                }
            ]
        )

    def iter_commits(self, owner, repository):
        return iter([{"sha": "anonymous123"}])

    def get_commit(self, owner, repository, sha):
        return {
            "sha": sha,
            "author": None,
            "commit": {
                "message": "Synthetic commit",
                "author": {
                    "name": "Student 1",
                    "email": self.email,
                    "date": "2026-03-01T09:00:00Z",
                },
            },
            "stats": {"additions": 4, "deletions": 1},
            "files": [{"filename": "src/main.py"}],
        }


class GitHubRepositoryServiceTests(SimpleTestCase):
    def test_transforms_repository_contributors_and_detailed_commits(self):
        snapshot = GitHubRepositoryService(FakeGitHubClient()).fetch("owner", "repo")

        self.assertEqual(snapshot.repository.github_id, 123)
        self.assertEqual(snapshot.repository.owner, "owner")
        self.assertEqual(len(snapshot.contributors), 1)
        self.assertEqual(snapshot.contributors[0].display_name, "Alice Example")
        self.assertEqual(snapshot.contributors[0].email, "")
        self.assertEqual(len(snapshot.commits), 1)
        self.assertEqual(snapshot.commits[0].additions, 10)
        self.assertEqual(snapshot.commits[0].deletions, 2)
        self.assertEqual(snapshot.commits[0].files_changed, 2)
        self.assertEqual(snapshot.commits[0].contributor_username, "alice")

    def test_transforms_anonymous_contributor_with_email(self):
        snapshot = GitHubRepositoryService(AnonymousGitHubClient()).fetch(
            "owner", "synthetic"
        )

        self.assertEqual(len(snapshot.contributors), 1)
        contributor = snapshot.contributors[0]
        self.assertIsNone(contributor.github_username)
        self.assertEqual(contributor.display_name, "Student 1")
        self.assertEqual(contributor.email, "student1@example.test")
        self.assertEqual(contributor.avatar_url, "")
        self.assertIsNone(snapshot.commits[0].contributor_username)

    def test_uses_name_as_anonymous_fallback_when_email_is_missing(self):
        snapshot = GitHubRepositoryService(
            AnonymousGitHubClient(email="")
        ).fetch("owner", "synthetic")

        self.assertEqual(len(snapshot.contributors), 1)
        self.assertIsNone(snapshot.contributors[0].github_username)
        self.assertEqual(snapshot.contributors[0].display_name, "Student 1")
        self.assertEqual(snapshot.contributors[0].email, "")


class RepositorySyncServiceTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Software Engineering",
            code="SE101",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Git Analytics",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()

    def test_initial_sync_creates_repository_contributors_and_commits(self):
        result = self.service.persist(self.project, self.snapshot())

        self.assertTrue(result.repository_created)
        self.assertEqual(result.contributors_created, 1)
        self.assertEqual(result.commits_created, 1)
        self.assertEqual(Repository.objects.count(), 1)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)
        self.assertIsNotNone(result.repository.last_sync)
        self.assertEqual(
            Commit.objects.get().contributor,
            Contributor.objects.get(),
        )

    def test_second_sync_updates_without_duplicates(self):
        self.service.persist(self.project, self.snapshot())
        result = self.service.persist(self.project, self.snapshot())

        self.assertFalse(result.repository_created)
        self.assertEqual(result.contributors_created, 0)
        self.assertEqual(result.contributors_updated, 1)
        self.assertEqual(result.commits_created, 0)
        self.assertEqual(result.commits_existing, 1)
        self.assertEqual(Repository.objects.count(), 1)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)

    def test_commit_without_identifiable_contributor_is_saved(self):
        snapshot = self.snapshot(
            contributor_username=None,
            include_contributor=False,
            author_name="",
            author_email="",
        )

        result = self.service.persist(self.project, snapshot)

        self.assertEqual(result.commits_created, 1)
        self.assertEqual(Contributor.objects.count(), 0)
        self.assertIsNone(Commit.objects.get().contributor)

    def test_anonymous_contributor_is_idempotent_and_linked_by_email(self):
        snapshot = self.anonymous_snapshot()

        first = self.service.persist(self.project, snapshot)
        second = self.service.persist(self.project, snapshot)

        self.assertEqual(first.contributors_created, 1)
        self.assertEqual(second.contributors_created, 0)
        self.assertEqual(second.contributors_updated, 1)
        self.assertEqual(Contributor.objects.count(), 1)
        contributor = Contributor.objects.get()
        self.assertIsNone(contributor.github_username)
        self.assertEqual(contributor.email, "student1@example.test")
        self.assertEqual(Commit.objects.get().contributor, contributor)

    def test_github_and_anonymous_contributors_coexist(self):
        recorded_at = datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc)
        snapshot = self.snapshot()
        snapshot = GitHubRepositorySnapshot(
            repository=snapshot.repository,
            contributors=(
                *snapshot.contributors,
                GitHubContributorData(
                    github_username=None,
                    display_name="Student 1",
                    email="student1@example.test",
                    avatar_url="",
                ),
            ),
            commits=(
                *snapshot.commits,
                GitHubCommitData(
                    sha="anonymous123",
                    message="Synthetic commit",
                    author_name="Student 1",
                    author_email="student1@example.test",
                    committed_at=recorded_at,
                    additions=4,
                    deletions=1,
                    files_changed=1,
                    contributor_username=None,
                ),
            ),
        )

        self.service.persist(self.project, snapshot)

        self.assertEqual(Contributor.objects.count(), 2)
        github_contributor = Contributor.objects.get(github_username="alice")
        anonymous_contributor = Contributor.objects.get(github_username__isnull=True)
        self.assertEqual(
            Commit.objects.get(sha="abc123").contributor,
            github_contributor,
        )
        self.assertEqual(
            Commit.objects.get(sha="anonymous123").contributor,
            anonymous_contributor,
        )

    def test_anonymous_contributor_without_email_is_linked_by_name(self):
        snapshot = self.anonymous_snapshot(email="")

        self.service.persist(self.project, snapshot)
        self.service.persist(self.project, snapshot)

        self.assertEqual(Contributor.objects.count(), 1)
        contributor = Contributor.objects.get()
        self.assertEqual(contributor.display_name, "Student 1")
        self.assertEqual(contributor.email, "")
        self.assertEqual(Commit.objects.get().contributor, contributor)

    def snapshot(
        self,
        *,
        contributor_username="alice",
        include_contributor=True,
        author_name="Alice Example",
        author_email="alice@example.com",
    ):
        recorded_at = datetime(2026, 1, 2, 10, 0, tzinfo=timezone.utc)
        contributors = ()
        if include_contributor:
            contributors = (
                GitHubContributorData(
                    github_username="alice",
                    display_name="Alice Example",
                    email="alice@example.com",
                    avatar_url="https://example.com/a.png",
                ),
            )

        return GitHubRepositorySnapshot(
            repository=GitHubRepositoryData(
                github_id=123,
                name="repo",
                owner="owner",
                github_url="https://github.com/owner/repo",
                default_branch="main",
                created_at=recorded_at,
                updated_at=recorded_at,
            ),
            contributors=contributors,
            commits=(
                GitHubCommitData(
                    sha="abc123",
                    message="Initial commit",
                    author_name=author_name,
                    author_email=author_email,
                    committed_at=recorded_at,
                    additions=10,
                    deletions=2,
                    files_changed=2,
                    contributor_username=contributor_username,
                ),
            ),
        )

    def anonymous_snapshot(self, *, email="student1@example.test"):
        snapshot = self.snapshot(
            contributor_username=None,
            include_contributor=False,
            author_name="Student 1",
            author_email=email,
        )
        return GitHubRepositorySnapshot(
            repository=snapshot.repository,
            contributors=(
                GitHubContributorData(
                    github_username=None,
                    display_name="Student 1",
                    email=email,
                    avatar_url="",
                ),
            ),
            commits=snapshot.commits,
        )
