from datetime import datetime, timezone

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject
from apps.users.models import User

from .admin import IssueAdmin, IssueCommentAdmin
from .models import Issue, IssueComment, Repository


class IssueProfessorAdminTests(TestCase):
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

        self.issue_a, self.comment_a = self.create_academic_data(
            "A", self.professor_a, 101
        )
        self.issue_b, self.comment_b = self.create_academic_data(
            "B", self.professor_b, 102
        )
        self.factory = RequestFactory()
        self.issue_admin = IssueAdmin(Issue, admin.site)
        self.comment_admin = IssueCommentAdmin(IssueComment, admin.site)

    def test_professors_only_see_issues_and_comments_from_their_subjects(self):
        for user, visible_issue, hidden_issue, visible_comment, hidden_comment in (
            (
                self.professor_a,
                self.issue_a,
                self.issue_b,
                self.comment_a,
                self.comment_b,
            ),
            (
                self.professor_b,
                self.issue_b,
                self.issue_a,
                self.comment_b,
                self.comment_a,
            ),
        ):
            with self.subTest(user=user.username):
                request = self.request(user)
                issues = self.issue_admin.get_queryset(request)
                comments = self.comment_admin.get_queryset(request)
                self.assertIn(visible_issue, issues)
                self.assertNotIn(hidden_issue, issues)
                self.assertIn(visible_comment, comments)
                self.assertNotIn(hidden_comment, comments)

    def test_object_permissions_reject_another_professors_data(self):
        request = self.request(self.professor_a)

        for model_admin, own, other in (
            (self.issue_admin, self.issue_a, self.issue_b),
            (self.comment_admin, self.comment_a, self.comment_b),
        ):
            with self.subTest(model=own.__class__.__name__):
                self.assertTrue(model_admin.has_view_permission(request, own))
                self.assertTrue(model_admin.has_change_permission(request, own))
                self.assertTrue(model_admin.has_delete_permission(request, own))
                self.assertFalse(model_admin.has_view_permission(request, other))
                self.assertFalse(model_admin.has_change_permission(request, other))
                self.assertFalse(model_admin.has_delete_permission(request, other))

    def test_issue_foreign_keys_are_scoped_to_professor(self):
        request = self.request(self.professor_a)
        repository_field = self.issue_admin.formfield_for_foreignkey(
            Issue._meta.get_field("repository"), request
        )
        issue_field = self.comment_admin.formfield_for_foreignkey(
            IssueComment._meta.get_field("issue"), request
        )

        self.assertQuerySetEqual(
            repository_field.queryset,
            [self.issue_a.repository],
        )
        self.assertQuerySetEqual(issue_field.queryset, [self.issue_a])

    def test_superuser_sees_everything_and_student_has_no_academic_access(self):
        super_request = self.request(self.superuser)
        student_request = self.request(self.student)

        self.assertEqual(self.issue_admin.get_queryset(super_request).count(), 2)
        self.assertEqual(self.comment_admin.get_queryset(super_request).count(), 2)
        for model_admin in (self.issue_admin, self.comment_admin):
            self.assertFalse(model_admin.has_module_permission(student_request))
            self.assertFalse(model_admin.has_view_permission(student_request))
            self.assertFalse(model_admin.get_queryset(student_request).exists())

    def create_user(self, username, role):
        return User.objects.create_user(
            username=username,
            role=role,
            is_staff=True,
        )

    def create_academic_data(self, suffix, professor, github_id):
        subject = Subject.objects.create(
            name=f"Subject {suffix}",
            code=f"ISSUE-{suffix}",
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
            github_url=f"https://github.com/example/repository-{suffix.lower()}",
            github_id=github_id,
            owner="example",
        )
        recorded_at = datetime(2026, 3, 1, tzinfo=timezone.utc)
        issue = Issue.objects.create(
            repository=repository,
            github_id=github_id * 10,
            number=1,
            title=f"Issue {suffix}",
            state=Issue.State.OPEN,
            github_url=f"{repository.github_url}/issues/1",
            github_created_at=recorded_at,
            github_updated_at=recorded_at,
        )
        comment = IssueComment.objects.create(
            issue=issue,
            github_id=github_id * 100,
            body=f"Comment {suffix}",
            github_url=f"{issue.github_url}#issuecomment-{github_id * 100}",
            github_created_at=recorded_at,
            github_updated_at=recorded_at,
        )
        return issue, comment

    def request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request
