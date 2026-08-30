from datetime import datetime, timezone

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject
from apps.users.models import User

from .admin import BranchAdmin
from .models import Branch, Repository


class BranchProfessorAdminTests(TestCase):
    def setUp(self):
        self.professor_a = self.create_user("professor-a", User.Role.PROFESSOR)
        self.professor_b = self.create_user("professor-b", User.Role.PROFESSOR)
        self.student = self.create_user("student", User.Role.STUDENT)
        self.superuser = User.objects.create_superuser(
            username="administrator",
            password="test-password",
        )
        permissions = Permission.objects.filter(
            content_type__app_label="repositories"
        )
        for user in (self.professor_a, self.professor_b, self.student):
            user.user_permissions.add(*permissions)

        self.branch_a = self.create_branch("A", self.professor_a, 101)
        self.branch_b = self.create_branch("B", self.professor_b, 102)
        self.factory = RequestFactory()
        self.model_admin = BranchAdmin(Branch, admin.site)

    def test_each_professor_only_sees_branches_from_their_subjects(self):
        for user, visible, hidden in (
            (self.professor_a, self.branch_a, self.branch_b),
            (self.professor_b, self.branch_b, self.branch_a),
        ):
            with self.subTest(user=user.username):
                request = self.request(user)
                queryset = self.model_admin.get_queryset(request)
                self.assertIn(visible, queryset)
                self.assertNotIn(hidden, queryset)
                self.assertTrue(
                    self.model_admin.has_view_permission(request, visible)
                )
                self.assertFalse(
                    self.model_admin.has_view_permission(request, hidden)
                )

    def test_superuser_sees_all_and_student_has_no_academic_access(self):
        super_request = self.request(self.superuser)
        student_request = self.request(self.student)

        self.assertEqual(
            self.model_admin.get_queryset(super_request).count(), 2
        )
        self.assertFalse(self.model_admin.has_module_permission(student_request))
        self.assertFalse(self.model_admin.get_queryset(student_request).exists())

    def test_repository_choices_are_scoped_to_professor(self):
        field = self.model_admin.formfield_for_foreignkey(
            Branch._meta.get_field("repository"),
            self.request(self.professor_a),
        )

        self.assertQuerySetEqual(field.queryset, [self.branch_a.repository])

    def create_user(self, username, role):
        return User.objects.create_user(
            username=username,
            role=role,
            is_staff=True,
        )

    def create_branch(self, suffix, professor, github_id):
        subject = Subject.objects.create(
            name=f"Subject {suffix}",
            code=f"BRANCH-{suffix}",
            academic_year="2026-2027",
        )
        subject.professors.add(professor)
        project = Project.objects.create(
            subject=subject,
            title=f"Project {suffix}",
            academic_year="2026-2027",
        )
        repository = Repository.objects.create(
            project=project,
            name=f"repository-{suffix.lower()}",
            owner="example",
            github_id=github_id,
            github_url=f"https://github.com/example/repository-{suffix.lower()}",
        )
        return Branch.objects.create(
            repository=repository,
            name="main",
            head_sha="a" * 40,
            is_default=True,
            last_synced_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )

    def request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request
