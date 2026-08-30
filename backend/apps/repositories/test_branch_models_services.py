from datetime import datetime, timezone

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.github_api.services import GitHubRepositoryService
from apps.github_api.test_branches import BranchGitHubClient, branch_payload
from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import Branch, Repository
from .services import RepositorySyncService


class BranchSyncServiceTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Git Branching",
            code="BRANCH-SYNC",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Branch synchronization",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()

    def test_first_sync_creates_multiple_branches_and_marks_only_default(self):
        result = self.persist(
            [
                branch_payload(name="main", protected=True),
                branch_payload(name="develop", head_sha="b" * 40),
                branch_payload(name="feature/login", head_sha="c" * 40),
            ]
        )

        self.assertEqual(result.branches_created, 3)
        self.assertEqual(result.branches_updated, 0)
        self.assertEqual(Branch.objects.count(), 3)
        self.assertTrue(Branch.objects.get(name="main").is_default)
        self.assertFalse(Branch.objects.get(name="develop").is_default)
        self.assertFalse(Branch.objects.get(name="feature/login").is_default)
        self.assertTrue(Branch.objects.get(name="main").protected)
        self.assertIsNotNone(Branch.objects.get(name="main").last_synced_at)

    def test_second_sync_updates_head_and_protected_without_duplicates(self):
        self.persist([branch_payload(head_sha="aaa111", protected=False)])

        result = self.persist(
            [branch_payload(head_sha="bbb222", protected=True)]
        )

        self.assertEqual(result.branches_created, 0)
        self.assertEqual(result.branches_updated, 1)
        self.assertEqual(Branch.objects.filter(name="main").count(), 1)
        branch = Branch.objects.get(name="main")
        self.assertEqual(branch.head_sha, "bbb222")
        self.assertTrue(branch.protected)
        self.assertTrue(branch.head_commit_url.endswith("/bbb222"))

    def test_default_branch_change_unmarks_old_default(self):
        branches = [
            branch_payload(name="main"),
            branch_payload(name="develop", head_sha="b" * 40),
            branch_payload(name="feature/login", head_sha="c" * 40),
        ]
        self.persist(branches, default_branch="main")

        self.persist(branches, default_branch="develop")

        self.assertFalse(Branch.objects.get(name="main").is_default)
        self.assertTrue(Branch.objects.get(name="develop").is_default)
        self.assertFalse(Branch.objects.get(name="feature/login").is_default)
        self.assertEqual(Branch.objects.filter(is_default=True).count(), 1)
        self.assertEqual(Repository.objects.get().default_branch, "develop")

    def test_zero_and_missing_remote_branches_do_not_delete_history(self):
        self.persist([branch_payload(), branch_payload(name="old-feature")])

        result = self.persist([])

        self.assertEqual(result.branches_created, 0)
        self.assertEqual(result.branches_updated, 0)
        self.assertEqual(Branch.objects.count(), 2)

    def persist(self, branches, *, default_branch="main"):
        snapshot = GitHubRepositoryService(
            BranchGitHubClient(branches, default_branch=default_branch)
        ).fetch("owner", "repo")
        return self.service.persist(self.project, snapshot)


class BranchModelTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Branch model",
            code="BRANCH-MODEL",
            academic_year="2026-2027",
        )
        project = Project.objects.create(
            subject=subject,
            title="Branch model",
            academic_year="2026-2027",
        )
        self.repository = self.create_repository(project, "repo", 123)
        self.synced_at = datetime(2026, 3, 1, tzinfo=timezone.utc)

    def test_repository_has_many_branches_with_protection_data(self):
        protected = self.create_branch(
            self.repository,
            "main",
            protected=True,
            is_default=True,
            protection={"required_status_checks": {"contexts": ["ci"]}},
        )
        unprotected = self.create_branch(
            self.repository,
            "feature/login",
            protected=False,
            protection=None,
        )

        self.assertEqual(self.repository.branches.count(), 2)
        self.assertTrue(protected.protected)
        self.assertTrue(protected.is_default)
        self.assertEqual(protected.head_sha, "a" * 40)
        self.assertEqual(
            protected.protection["required_status_checks"]["contexts"], ["ci"]
        )
        self.assertFalse(unprotected.protected)
        self.assertIsNone(unprotected.protection)

    def test_branch_name_is_unique_per_repository_but_reusable_elsewhere(self):
        self.create_branch(self.repository, "main")

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_branch(self.repository, "main")

        other_repository = self.create_repository(
            self.repository.project, "other-repo", 124
        )
        self.create_branch(other_repository, "main")
        self.assertEqual(Branch.objects.filter(name="main").count(), 2)

    def test_database_allows_only_one_default_per_repository(self):
        self.create_branch(self.repository, "main", is_default=True)

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_branch(self.repository, "develop", is_default=True)

    def create_repository(self, project, name, github_id):
        return Repository.objects.create(
            project=project,
            name=name,
            owner="owner",
            github_id=github_id,
            github_url=f"https://github.com/owner/{name}",
        )

    def create_branch(
        self,
        repository,
        name,
        *,
        protected=False,
        is_default=False,
        protection=None,
    ):
        return Branch.objects.create(
            repository=repository,
            name=name,
            head_sha="a" * 40,
            protected=protected,
            is_default=is_default,
            protection=protection,
            last_synced_at=self.synced_at,
        )
