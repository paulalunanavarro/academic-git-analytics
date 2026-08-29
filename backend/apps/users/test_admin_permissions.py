from datetime import datetime, timezone

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.analytics.admin import RepositoryMetricsAdmin
from apps.analytics.models import RepositoryMetrics
from apps.projects.admin import ProjectAdmin
from apps.projects.models import Project
from apps.repositories.admin import CommitAdmin, ContributorAdmin, RepositoryAdmin
from apps.repositories.models import Commit, Contributor, Repository
from apps.subjects.admin import SubjectAdmin
from apps.subjects.models import Subject

from .models import User


class ProfessorAdminPermissionTests(TestCase):
    managed_app_labels = ("subjects", "projects", "repositories", "analytics")

    def setUp(self):
        self.professor_a = self._professor("professor-a")
        self.professor_b = self._professor("professor-b")
        self.student = User.objects.create_user(
            username="student",
            role=User.Role.STUDENT,
            is_staff=True,
        )
        self.superuser = User.objects.create_superuser(
            username="administrator",
            password="test-password",
        )
        permissions = Permission.objects.filter(
            content_type__app_label__in=self.managed_app_labels
        )
        for user in (self.professor_a, self.professor_b, self.student):
            user.user_permissions.add(*permissions)

        self.subject_a = self._subject("A", self.professor_a)
        self.subject_b = self._subject("B", self.professor_b)
        self.project_a = self._project("Project A", self.subject_a)
        self.project_b = self._project("Project B", self.subject_b)
        self.repository_a = self._repository("repository-a", self.project_a, 101)
        self.repository_b = self._repository("repository-b", self.project_b, 102)
        self.contributor_a = self._contributor("Student A", self.repository_a)
        self.contributor_b = self._contributor("Student B", self.repository_b)
        self.commit_a = self._commit("a" * 40, self.repository_a, self.contributor_a)
        self.commit_b = self._commit("b" * 40, self.repository_b, self.contributor_b)
        self.metrics_a = RepositoryMetrics.objects.create(repository=self.repository_a)
        self.metrics_b = RepositoryMetrics.objects.create(repository=self.repository_b)
        self.factory = RequestFactory()
        self.admins = {
            Subject: SubjectAdmin(Subject, admin.site),
            Project: ProjectAdmin(Project, admin.site),
            Repository: RepositoryAdmin(Repository, admin.site),
            Contributor: ContributorAdmin(Contributor, admin.site),
            Commit: CommitAdmin(Commit, admin.site),
            RepositoryMetrics: RepositoryMetricsAdmin(
                RepositoryMetrics,
                admin.site,
            ),
        }

    def test_each_professor_only_sees_resources_from_their_subjects(self):
        cases = (
            (Subject, self.subject_a, self.subject_b),
            (Project, self.project_a, self.project_b),
            (Repository, self.repository_a, self.repository_b),
            (Contributor, self.contributor_a, self.contributor_b),
            (Commit, self.commit_a, self.commit_b),
            (RepositoryMetrics, self.metrics_a, self.metrics_b),
        )

        for user, own_index in ((self.professor_a, 1), (self.professor_b, 2)):
            request = self._request(user)
            for model, object_a, object_b in cases:
                with self.subTest(user=user.username, model=model.__name__):
                    expected = object_a if own_index == 1 else object_b
                    hidden = object_b if own_index == 1 else object_a
                    queryset = self.admins[model].get_queryset(request)
                    self.assertIn(expected, queryset)
                    self.assertNotIn(hidden, queryset)

    def test_object_permissions_reject_other_professors_resources(self):
        request = self._request(self.professor_a)

        for model, own, other in (
            (Subject, self.subject_a, self.subject_b),
            (Project, self.project_a, self.project_b),
            (Repository, self.repository_a, self.repository_b),
            (Contributor, self.contributor_a, self.contributor_b),
            (Commit, self.commit_a, self.commit_b),
            (RepositoryMetrics, self.metrics_a, self.metrics_b),
        ):
            with self.subTest(model=model.__name__):
                model_admin = self.admins[model]
                self.assertTrue(model_admin.has_view_permission(request, own))
                self.assertTrue(model_admin.has_change_permission(request, own))
                self.assertTrue(model_admin.has_delete_permission(request, own))
                self.assertFalse(model_admin.has_view_permission(request, other))
                self.assertFalse(model_admin.has_change_permission(request, other))
                self.assertFalse(model_admin.has_delete_permission(request, other))

    def test_project_and_repository_foreign_keys_are_scoped(self):
        request = self._request(self.professor_a)
        project_admin = self.admins[Project]
        repository_admin = self.admins[Repository]

        subject_field = project_admin.formfield_for_foreignkey(
            Project._meta.get_field("subject"),
            request,
        )
        project_field = repository_admin.formfield_for_foreignkey(
            Repository._meta.get_field("project"),
            request,
        )

        self.assertQuerySetEqual(subject_field.queryset, [self.subject_a])
        self.assertQuerySetEqual(project_field.queryset, [self.project_a])

    def test_student_cannot_access_or_query_academic_admin(self):
        request = self._request(self.student)

        self.assertFalse(self.student.is_staff)
        for model_admin in self.admins.values():
            self.assertFalse(model_admin.has_module_permission(request))
            self.assertFalse(model_admin.has_add_permission(request))
            self.assertFalse(model_admin.has_view_permission(request))
            self.assertFalse(model_admin.get_queryset(request).exists())

        self.client.force_login(self.student)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)

    def test_professor_can_enter_admin_and_superuser_can_manage_everything(self):
        self.client.force_login(self.professor_a)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

        request = self._request(self.superuser)
        for model, model_admin in self.admins.items():
            with self.subTest(model=model.__name__):
                self.assertEqual(
                    model_admin.get_queryset(request).count(),
                    model.objects.count(),
                )
                self.assertTrue(model_admin.has_add_permission(request))

    def _professor(self, username):
        return User.objects.create_user(
            username=username,
            role=User.Role.PROFESSOR,
            is_staff=True,
        )

    def _subject(self, suffix, professor):
        subject = Subject.objects.create(
            name=f"Subject {suffix}",
            code=f"SUB-{suffix}",
            academic_year="2026-2027",
        )
        subject.professors.add(professor)
        return subject

    def _project(self, title, subject):
        return Project.objects.create(
            subject=subject,
            title=title,
            academic_year="2026-2027",
        )

    def _repository(self, name, project, github_id):
        return Repository.objects.create(
            project=project,
            name=name,
            github_url=f"https://github.com/example/{name}",
            github_id=github_id,
            owner="example",
        )

    def _contributor(self, display_name, repository):
        return Contributor.objects.create(
            repository=repository,
            display_name=display_name,
            email=f"{display_name.lower().replace(' ', '.')}@example.test",
        )

    def _commit(self, sha, repository, contributor):
        return Commit.objects.create(
            repository=repository,
            contributor=contributor,
            sha=sha,
            message="Academic commit",
            author_name=contributor.display_name,
            author_email=contributor.email,
            committed_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )

    def _request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request
