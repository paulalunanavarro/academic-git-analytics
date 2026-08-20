from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import Contributor, Repository


class ContributorConstraintTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Software Engineering",
            code="SE-CONSTRAINTS",
            academic_year="2026-2027",
        )
        project = Project.objects.create(
            subject=subject,
            title="Contributor constraints",
            academic_year="2026-2027",
        )
        self.repository = Repository.objects.create(
            project=project,
            name="repository-one",
            github_url="https://github.com/example/repository-one",
            github_id=1001,
            owner="example",
        )

    def test_github_username_is_unique_case_insensitively_per_repository(self):
        Contributor.objects.create(
            repository=self.repository,
            github_username="Alice",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Contributor.objects.create(
                repository=self.repository,
                github_username="alice",
            )

    def test_anonymous_email_is_unique_case_insensitively_per_repository(self):
        Contributor.objects.create(
            repository=self.repository,
            github_username=None,
            display_name="Student 1",
            email="Student1@example.test",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Contributor.objects.create(
                repository=self.repository,
                github_username=None,
                display_name="Another name",
                email="student1@example.test",
            )

    def test_anonymous_name_is_unique_when_email_is_unavailable(self):
        Contributor.objects.create(
            repository=self.repository,
            github_username=None,
            display_name="Student 1",
            email="",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Contributor.objects.create(
                repository=self.repository,
                github_username=None,
                display_name="student 1",
                email="",
            )

    def test_contributor_identities_are_scoped_to_repository(self):
        second_repository = Repository.objects.create(
            project=self.repository.project,
            name="repository-two",
            github_url="https://github.com/example/repository-two",
            github_id=1002,
            owner="example",
        )

        for repository in (self.repository, second_repository):
            Contributor.objects.create(
                repository=repository,
                github_username=None,
                display_name="Student 1",
                email="student1@example.test",
            )

        self.assertEqual(Contributor.objects.count(), 2)
