from datetime import datetime, timezone
from io import StringIO
import json
import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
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
    GitHubStatisticResponse,
)
from .services import (
    AcademicContextMismatchError,
    GitHubCommitData,
    GitHubContributorData,
    GitHubRepositoryData,
    GitHubRepositoryService,
    GitHubRepositorySnapshot,
    RepositoryAcademicContext,
    SyntheticContributorIdentity,
    SyntheticManifestError,
    SyntheticRepositoryManifest,
    validate_repository_academic_context,
)


def api_response(
    status_code,
    payload,
    *,
    content=b"",
    links=None,
    headers=None,
    reason="",
):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload
    response.links = links or {}
    response.headers = headers or {}
    response.reason = reason
    response.content = content
    return response


class GitHubClientTests(SimpleTestCase):
    def test_repository_file_uses_raw_contents_endpoint_and_ref(self):
        session = Mock()
        session.get.return_value = api_response(
            200,
            None,
            content=b'{"synthetic": true}',
        )
        client = GitHubClient(None, session=session)

        content = client.get_repository_file(
            "example owner",
            "example repo",
            "docs/synthetic manifest.json",
            ref="develop",
        )

        self.assertEqual(content, b'{"synthetic": true}')
        request = session.get.call_args
        self.assertEqual(
            request.args[0],
            "https://api.github.com/repos/example%20owner/"
            "example%20repo/contents/docs/synthetic%20manifest.json",
        )
        self.assertEqual(request.kwargs["params"], {"ref": "develop"})
        self.assertEqual(
            request.kwargs["headers"]["Accept"],
            "application/vnd.github.raw+json",
        )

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

    def iter_issues(self, owner, repository):
        return iter(())

    def iter_issue_comments(self, owner, repository):
        return iter(())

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


class ManifestGitHubClient(FakeGitHubClient):
    def __init__(self, manifest=None, *, raw_content=None, missing=False):
        self.manifest = manifest
        self.raw_content = raw_content
        self.missing = missing
        self.activity_calls = 0

    def get_repository_file(self, owner, repository, path, ref=None):
        if self.missing:
            raise GitHubNotFoundError("File not found")
        if self.raw_content is not None:
            return self.raw_content
        return json.dumps(self.manifest).encode("utf-8")

    def iter_contributors(self, owner, repository):
        self.activity_calls += 1
        yield from super().iter_contributors(owner, repository)

    def iter_commits(self, owner, repository):
        self.activity_calls += 1
        yield from super().iter_commits(owner, repository)


class SyntheticAnonymousManifestGitHubClient(ManifestGitHubClient):
    def __init__(self, manifest, *, email):
        super().__init__(manifest)
        self.email = email

    def iter_contributors(self, owner, repository):
        self.activity_calls += 1
        yield {
            "name": "Student 1",
            "email": self.email,
            "type": "Anonymous",
            "contributions": 1,
        }

    def iter_commits(self, owner, repository):
        self.activity_calls += 1
        yield {"sha": "anonymous123"}

    def get_commit(self, owner, repository, sha):
        return AnonymousGitHubClient(email=self.email).get_commit(
            owner,
            repository,
            sha,
        )


class GitHubRepositoryServiceTests(SimpleTestCase):
    def test_loads_synthetic_academic_context_and_ignores_actual_count(self):
        client = ManifestGitHubClient(
            {
                "synthetic": True,
                "academic_context": {
                    "work_type": "assignment",
                    "collaboration_mode": "group",
                    "expected_contributors": 4,
                    "actual_contributors": 1,
                },
            }
        )

        context = GitHubRepositoryService(
            client
        ).fetch_synthetic_academic_context("owner", "repo", ref="main")

        self.assertEqual(
            context,
            RepositoryAcademicContext("assignment", "group", 4),
        )

    def test_loads_new_and_legacy_synthetic_identities(self):
        client = ManifestGitHubClient(
            {
                "synthetic": True,
                "academic_context": {
                    "work_type": "assignment",
                    "collaboration_mode": "group",
                    "expected_contributors": 2,
                },
                "identities": [
                    {
                        "synthetic_student_id": "SYN-repo-01",
                        "name": "Student 1",
                        "email": "student1.repo@example.test",
                    },
                    {
                        "name": "Student 2",
                        "email": "student2@example.test",
                    },
                ],
            }
        )

        manifest = GitHubRepositoryService(client).fetch_synthetic_manifest(
            "owner",
            "repo",
            ref="main",
        )

        self.assertEqual(
            manifest,
            SyntheticRepositoryManifest(
                academic_context=RepositoryAcademicContext(
                    "assignment",
                    "group",
                    2,
                ),
                identities=(
                    SyntheticContributorIdentity(
                        "SYN-repo-01",
                        "Student 1",
                        "student1.repo@example.test",
                    ),
                    SyntheticContributorIdentity(
                        None,
                        "Student 2",
                        "student2@example.test",
                    ),
                ),
            ),
        )

    def test_missing_manifest_is_allowed(self):
        context = GitHubRepositoryService(
            ManifestGitHubClient(missing=True)
        ).fetch_synthetic_academic_context("owner", "repo", ref="main")

        self.assertIsNone(context)

    def test_non_synthetic_manifest_is_ignored(self):
        context = GitHubRepositoryService(
            ManifestGitHubClient({"synthetic": False})
        ).fetch_synthetic_academic_context("owner", "repo", ref="main")

        self.assertIsNone(context)

    def test_invalid_json_manifest_is_rejected(self):
        service = GitHubRepositoryService(
            ManifestGitHubClient(raw_content=b"not-json")
        )

        with self.assertRaisesRegex(SyntheticManifestError, "valid UTF-8 JSON"):
            service.fetch_synthetic_academic_context("owner", "repo", ref="main")

    def test_synthetic_manifest_without_academic_context_is_rejected(self):
        service = GitHubRepositoryService(
            ManifestGitHubClient({"synthetic": True})
        )

        with self.assertRaisesRegex(SyntheticManifestError, "academic_context"):
            service.fetch_synthetic_academic_context("owner", "repo", ref="main")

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

    def test_synthetic_identity_is_resolved_preferentially_by_email(self):
        identities = (
            SyntheticContributorIdentity(
                "SYN-wrong-name-match",
                "Student 1",
                "other@example.test",
            ),
            SyntheticContributorIdentity(
                "SYN-email-match",
                "Different name",
                "student1.repo@example.test",
            ),
        )

        snapshot = GitHubRepositoryService(
            AnonymousGitHubClient(email="STUDENT1.REPO@example.test")
        ).fetch("owner", "repo", synthetic_identities=identities)

        self.assertEqual(
            snapshot.contributors[0].synthetic_student_id,
            "SYN-email-match",
        )

    def test_ambiguous_name_does_not_assign_synthetic_identity(self):
        identities = (
            SyntheticContributorIdentity("SYN-one-01", "Student 1", ""),
            SyntheticContributorIdentity("SYN-two-01", "student 1", ""),
        )

        snapshot = GitHubRepositoryService(
            AnonymousGitHubClient(email="")
        ).fetch("owner", "repo", synthetic_identities=identities)

        self.assertIsNone(snapshot.contributors[0].synthetic_student_id)


class AcademicContextValidationTests(SimpleTestCase):
    repository = GitHubRepositoryData(
        github_id=123,
        name="synthetic-repository",
        owner="example-owner",
        github_url="https://github.com/example-owner/synthetic-repository",
        default_branch="main",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )

    def test_matching_context_is_allowed(self):
        validate_repository_academic_context(
            self._project("assignment", "group", 4),
            self.repository,
            RepositoryAcademicContext("assignment", "group", 4),
        )

    def test_each_academic_field_mismatch_is_reported(self):
        cases = (
            (
                self._project("assignment", "individual", 1),
                RepositoryAcademicContext("exam", "individual", 1),
                "work_type",
            ),
            (
                self._project("assignment", "group", 4),
                RepositoryAcademicContext("assignment", "individual", 1),
                "collaboration_mode",
            ),
            (
                self._project("assignment", "group", 3),
                RepositoryAcademicContext("assignment", "group", 4),
                "expected_contributors",
            ),
        )

        for project, context, mismatched_field in cases:
            with self.subTest(field=mismatched_field):
                with self.assertRaisesRegex(
                    AcademicContextMismatchError,
                    mismatched_field,
                ) as raised:
                    validate_repository_academic_context(
                        project,
                        self.repository,
                        context,
                    )

                message = str(raised.exception)
                self.assertIn("example-owner/synthetic-repository", message)
                self.assertIn(f"Project {project.pk}", message)
                self.assertIn("Synchronization cancelled", message)

    def _project(self, work_type, collaboration_mode, expected_contributors):
        return SimpleNamespace(
            pk=3,
            work_type=work_type,
            collaboration_mode=collaboration_mode,
            expected_contributors=expected_contributors,
        )


class SyncGitHubRepositoryCommandTests(TestCase):
    def setUp(self):
        self.subject = Subject.objects.create(
            name="Software Engineering",
            code="SYNC-CONTEXT",
            academic_year="2026-2027",
        )
        self.group_project = self._project(
            "Group assignment",
            work_type="assignment",
            collaboration_mode="group",
            expected_contributors=4,
        )

    def test_matching_context_with_one_actual_contributor_is_synchronized(self):
        client = ManifestGitHubClient(
            self._manifest(
                work_type="assignment",
                collaboration_mode="group",
                expected_contributors=4,
                actual_contributors=1,
            )
        )

        self._sync(client, self.group_project)

        self.assertEqual(Repository.objects.count(), 1)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)
        self.assertIsNotNone(Repository.objects.get().last_sync)

    def test_repository_without_manifest_is_synchronized_normally(self):
        self._sync(ManifestGitHubClient(missing=True), self.group_project)

        self.assertEqual(Repository.objects.count(), 1)
        self.assertIsNone(Contributor.objects.get().synthetic_student_id)
        self.assertEqual(Commit.objects.count(), 1)

    def test_each_context_mismatch_cancels_before_activity_or_writes(self):
        individual_assignment = self._project(
            "Individual assignment",
            work_type="assignment",
            collaboration_mode="individual",
            expected_contributors=1,
        )
        three_person_group = self._project(
            "Three-person group",
            work_type="assignment",
            collaboration_mode="group",
            expected_contributors=3,
        )
        cases = (
            (
                individual_assignment,
                self._manifest("exam", "individual", 1, 1),
                "work_type",
            ),
            (
                self.group_project,
                self._manifest("assignment", "individual", 1, 1),
                "collaboration_mode",
            ),
            (
                three_person_group,
                self._manifest("assignment", "group", 4, 1),
                "expected_contributors",
            ),
        )

        for project, manifest, mismatched_field in cases:
            with self.subTest(field=mismatched_field):
                client = ManifestGitHubClient(manifest)

                with self.assertRaisesRegex(CommandError, mismatched_field):
                    self._sync(client, project)

                self.assertEqual(client.activity_calls, 0)
                self.assertEqual(Repository.objects.count(), 0)
                self.assertEqual(Contributor.objects.count(), 0)
                self.assertEqual(Commit.objects.count(), 0)

    def test_invalid_and_legacy_synthetic_manifests_create_no_data(self):
        clients = (
            ManifestGitHubClient(raw_content=b"not-json"),
            ManifestGitHubClient({"synthetic": True}),
        )

        for client in clients:
            with self.subTest(raw_content=client.raw_content):
                with self.assertRaises(CommandError):
                    self._sync(client, self.group_project)

                self.assertEqual(client.activity_calls, 0)
                self.assertFalse(Repository.objects.exists())
                self.assertFalse(Contributor.objects.exists())
                self.assertFalse(Commit.objects.exists())

    def test_compatible_second_sync_remains_idempotent(self):
        client = ManifestGitHubClient(self._manifest())

        self._sync(client, self.group_project)
        output = self._sync(client, self.group_project)

        self.assertEqual(Repository.objects.count(), 1)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)
        self.assertIn("Commits creados: 0", output)
        self.assertIn("Commits existentes: 1", output)
        self.assertIn("Issues creadas: 0", output)
        self.assertIn("Comentarios de Issues creados: 0", output)

    def test_new_synthetic_identity_reaches_contributor_idempotently(self):
        identity = {
            "synthetic_student_id": "SYN-synthetic-repository-01",
            "name": "Student 1",
            "email": "student1.synthetic-repository@example.test",
        }
        client = SyntheticAnonymousManifestGitHubClient(
            self._manifest(identities=[identity]),
            email=identity["email"],
        )

        self._sync(client, self.group_project)
        self._sync(client, self.group_project)

        self.assertEqual(Contributor.objects.count(), 1)
        contributor = Contributor.objects.get()
        self.assertEqual(
            contributor.synthetic_student_id,
            "SYN-synthetic-repository-01",
        )
        self.assertEqual(contributor.display_name, "Student 1")
        self.assertEqual(contributor.email, identity["email"])
        self.assertEqual(Commit.objects.get().contributor, contributor)

    def test_legacy_synthetic_identity_without_id_remains_supported(self):
        identity = {
            "name": "Student 1",
            "email": "student1@example.test",
        }
        client = SyntheticAnonymousManifestGitHubClient(
            self._manifest(identities=[identity]),
            email=identity["email"],
        )

        self._sync(client, self.group_project)

        self.assertEqual(Contributor.objects.count(), 1)
        self.assertIsNone(Contributor.objects.get().synthetic_student_id)

    def test_existing_repository_is_unchanged_after_context_mismatch(self):
        compatible_client = ManifestGitHubClient(self._manifest())
        self._sync(compatible_client, self.group_project)
        repository = Repository.objects.get()
        original_last_sync = repository.last_sync
        original_project_id = repository.project_id
        original_contributor = Contributor.objects.get()
        original_commit = Commit.objects.get()

        incompatible_client = ManifestGitHubClient(
            self._manifest("exam", "individual", 1, 1)
        )
        with self.assertRaises(CommandError):
            self._sync(incompatible_client, self.group_project)

        repository.refresh_from_db()
        original_contributor.refresh_from_db()
        original_commit.refresh_from_db()
        self.assertEqual(repository.project_id, original_project_id)
        self.assertEqual(repository.last_sync, original_last_sync)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)
        self.assertEqual(original_contributor.display_name, "Alice Example")
        self.assertEqual(original_commit.message, "Initial commit")
        self.assertEqual(incompatible_client.activity_calls, 0)

    def test_existing_repository_cannot_be_moved_to_another_project(self):
        client = ManifestGitHubClient(missing=True)
        self._sync(client, self.group_project)
        other_project = self._project("Other group")
        repository = Repository.objects.get()
        original_last_sync = repository.last_sync

        with self.assertRaisesRegex(CommandError, "already belongs to project"):
            self._sync(client, other_project)

        repository.refresh_from_db()
        self.assertEqual(repository.project, self.group_project)
        self.assertEqual(repository.last_sync, original_last_sync)
        self.assertEqual(Contributor.objects.count(), 1)
        self.assertEqual(Commit.objects.count(), 1)

    def _sync(self, client, project):
        output = StringIO()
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
                "example-owner",
                "synthetic-repository",
                project=project.pk,
                stdout=output,
            )
        return output.getvalue()

    def _manifest(
        self,
        work_type="assignment",
        collaboration_mode="group",
        expected_contributors=4,
        actual_contributors=1,
        identities=None,
    ):
        manifest = {
            "synthetic": True,
            "academic_context": {
                "work_type": work_type,
                "collaboration_mode": collaboration_mode,
                "expected_contributors": expected_contributors,
                "actual_contributors": actual_contributors,
            },
        }
        if identities is not None:
            manifest["identities"] = identities
        return manifest

    def _project(self, title, **context):
        return Project.objects.create(
            subject=self.subject,
            title=title,
            academic_year="2026-2027",
            **context,
        )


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
