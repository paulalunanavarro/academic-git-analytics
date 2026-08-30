from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.github_api.services import GitHubRepositoryService
from apps.github_api.test_branches import branch_payload
from apps.github_api.test_repository_statistics import (
    CODE_FREQUENCY,
    COMMIT_ACTIVITY,
    CONTRIBUTOR_ACTIVITY,
    PARTICIPATION,
    PUNCH_CARD,
    StatisticsGitHubClient,
    statistic_response,
)
from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import GitHubRepositoryStatistics
from .services import RepositorySyncService


class GitHubRepositoryStatisticsSyncTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Official GitHub statistics",
            code="STATISTICS-SYNC",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Statistics synchronization",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()

    def test_first_sync_creates_one_complete_statistics_object(self):
        result = self.persist()

        self.assertEqual(result.repository_statistics_created, 1)
        self.assertEqual(result.repository_statistics_updated, 0)
        statistics = GitHubRepositoryStatistics.objects.get()
        self.assertEqual(result.repository.github_statistics, statistics)
        self.assertEqual(statistics.commit_activity, COMMIT_ACTIVITY)
        self.assertEqual(statistics.code_frequency, CODE_FREQUENCY)
        self.assertEqual(statistics.contributor_activity, CONTRIBUTOR_ACTIVITY)
        self.assertEqual(statistics.participation, PARTICIPATION)
        self.assertEqual(statistics.punch_card, PUNCH_CARD)
        self.assertEqual(statistics.source_default_branch_sha, "a" * 40)
        self.assertIsNotNone(statistics.last_synced_at)
        self.assertIsNotNone(statistics.created_at)
        self.assertIsNotNone(statistics.updated_at)

    def test_second_sync_updates_the_same_object(self):
        self.persist()
        updated_commit_activity = [
            {"week": 1772323200, "total": 4, "days": [0, 1, 0, 3, 0, 0, 0]}
        ]

        result = self.persist(
            responses={
                "commit_activity": statistic_response(updated_commit_activity)
            }
        )

        self.assertEqual(result.repository_statistics_created, 0)
        self.assertEqual(result.repository_statistics_updated, 1)
        self.assertEqual(GitHubRepositoryStatistics.objects.count(), 1)
        self.assertEqual(
            GitHubRepositoryStatistics.objects.get().commit_activity,
            updated_commit_activity,
        )

    def test_202_never_destroys_valid_code_frequency(self):
        self.persist()

        self.persist(
            responses={
                "code_frequency": statistic_response(
                    None,
                    state="pending",
                    http_status=202,
                )
            }
        )

        statistics = GitHubRepositoryStatistics.objects.get()
        self.assertEqual(statistics.code_frequency, CODE_FREQUENCY)

    def test_partial_sync_updates_available_blocks_and_preserves_others(self):
        self.persist()
        old_sha = GitHubRepositoryStatistics.objects.get().source_default_branch_sha
        updated_commit_activity = [
            {"week": 1772323200, "total": 5, "days": [0, 1, 0, 4, 0, 0, 0]}
        ]
        updated_code_frequency = [[1772323200, 40, -12]]

        self.persist(
            responses={
                "commit_activity": statistic_response(updated_commit_activity),
                "code_frequency": statistic_response(updated_code_frequency),
                "contributor_activity": statistic_response(
                    None,
                    state="pending",
                    http_status=202,
                ),
                "punch_card": statistic_response(
                    [],
                    state="empty",
                    http_status=204,
                ),
            },
            head_sha="b" * 40,
        )

        statistics = GitHubRepositoryStatistics.objects.get()
        self.assertEqual(statistics.commit_activity, updated_commit_activity)
        self.assertEqual(statistics.code_frequency, updated_code_frequency)
        self.assertEqual(
            statistics.contributor_activity,
            CONTRIBUTOR_ACTIVITY,
        )
        self.assertEqual(statistics.participation, PARTICIPATION)
        self.assertEqual(statistics.punch_card, [])
        self.assertEqual(statistics.source_default_branch_sha, old_sha)

    def test_official_aggregates_are_not_reconciled_with_commit_count(self):
        self.persist()

        statistics = GitHubRepositoryStatistics.objects.get()
        repository = statistics.repository
        self.assertEqual(repository.commits.count(), 0)
        self.assertEqual(statistics.commit_activity[0]["total"], 3)

    def test_one_to_one_relation_enforces_repository_uniqueness(self):
        self.persist()
        statistics = GitHubRepositoryStatistics.objects.get()

        with self.assertRaises(IntegrityError), transaction.atomic():
            GitHubRepositoryStatistics.objects.create(
                repository=statistics.repository,
                last_synced_at=timezone.now(),
            )

    def persist(self, *, responses=None, head_sha="a" * 40):
        snapshot = GitHubRepositoryService(
            StatisticsGitHubClient(
                responses=responses,
                branches=[branch_payload(head_sha=head_sha)],
            )
        ).fetch("owner", "repo")
        return self.service.persist(self.project, snapshot)
