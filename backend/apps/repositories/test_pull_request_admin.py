from datetime import datetime, timezone

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject
from apps.users.models import User

from .admin import (
    PullRequestAdmin,
    PullRequestCommentAdmin,
    PullRequestReviewAdmin,
    PullRequestReviewCommentAdmin,
)
from .models import (
    PullRequest,
    PullRequestComment,
    PullRequestReview,
    PullRequestReviewComment,
    Repository,
)


class PullRequestProfessorAdminTests(TestCase):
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

        self.resources_a = self.create_resources("A", self.professor_a, 101)
        self.resources_b = self.create_resources("B", self.professor_b, 102)
        self.factory = RequestFactory()
        self.admins = (
            PullRequestAdmin(PullRequest, admin.site),
            PullRequestCommentAdmin(PullRequestComment, admin.site),
            PullRequestReviewAdmin(PullRequestReview, admin.site),
            PullRequestReviewCommentAdmin(
                PullRequestReviewComment, admin.site
            ),
        )

    def test_each_professor_only_sees_their_pull_request_resources(self):
        for user, visible, hidden in (
            (self.professor_a, self.resources_a, self.resources_b),
            (self.professor_b, self.resources_b, self.resources_a),
        ):
            request = self.request(user)
            for model_admin, own, other in zip(
                self.admins, visible, hidden, strict=True
            ):
                with self.subTest(
                    user=user.username, model=own.__class__.__name__
                ):
                    queryset = model_admin.get_queryset(request)
                    self.assertIn(own, queryset)
                    self.assertNotIn(other, queryset)
                    self.assertTrue(
                        model_admin.has_view_permission(request, own)
                    )
                    self.assertFalse(
                        model_admin.has_view_permission(request, other)
                    )

    def test_superuser_sees_all_and_student_has_no_academic_access(self):
        super_request = self.request(self.superuser)
        student_request = self.request(self.student)

        for model_admin in self.admins:
            with self.subTest(model=model_admin.model.__name__):
                self.assertEqual(
                    model_admin.get_queryset(super_request).count(), 2
                )
                self.assertFalse(
                    model_admin.has_module_permission(student_request)
                )
                self.assertFalse(
                    model_admin.get_queryset(student_request).exists()
                )

    def test_foreign_key_choices_are_scoped_to_professor(self):
        request = self.request(self.professor_a)
        pull_admin, comment_admin, review_admin, review_comment_admin = self.admins
        repository_field = pull_admin.formfield_for_foreignkey(
            PullRequest._meta.get_field("repository"), request
        )
        comment_pull_field = comment_admin.formfield_for_foreignkey(
            PullRequestComment._meta.get_field("pull_request"), request
        )
        review_pull_field = review_admin.formfield_for_foreignkey(
            PullRequestReview._meta.get_field("pull_request"), request
        )
        review_comment_pull_field = review_comment_admin.formfield_for_foreignkey(
            PullRequestReviewComment._meta.get_field("pull_request"), request
        )
        review_field = review_comment_admin.formfield_for_foreignkey(
            PullRequestReviewComment._meta.get_field("review"), request
        )

        pull_request, _, review, _ = self.resources_a
        self.assertQuerySetEqual(repository_field.queryset, [pull_request.repository])
        self.assertQuerySetEqual(comment_pull_field.queryset, [pull_request])
        self.assertQuerySetEqual(review_pull_field.queryset, [pull_request])
        self.assertQuerySetEqual(review_comment_pull_field.queryset, [pull_request])
        self.assertQuerySetEqual(review_field.queryset, [review])

    def create_user(self, username, role):
        return User.objects.create_user(
            username=username,
            role=role,
            is_staff=True,
        )

    def create_resources(self, suffix, professor, github_id):
        subject = Subject.objects.create(
            name=f"Subject {suffix}",
            code=f"PR-{suffix}",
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
        recorded_at = datetime(2026, 3, 1, tzinfo=timezone.utc)
        pull_request = PullRequest.objects.create(
            repository=repository,
            github_id=github_id * 10,
            number=1,
            title=f"Pull request {suffix}",
            state="open",
            head_ref="feature",
            head_sha="a" * 40,
            base_ref="main",
            base_sha="b" * 40,
            github_url=f"{repository.github_url}/pull/1",
            github_created_at=recorded_at,
            github_updated_at=recorded_at,
        )
        comment = PullRequestComment.objects.create(
            pull_request=pull_request,
            github_id=github_id * 100,
            body=f"Comment {suffix}",
            github_url=f"{pull_request.github_url}#issuecomment-{github_id * 100}",
            github_created_at=recorded_at,
            github_updated_at=recorded_at,
        )
        review = PullRequestReview.objects.create(
            pull_request=pull_request,
            github_id=github_id * 1000,
            author_login=f"reviewer-{suffix.lower()}",
            state="APPROVED",
            submitted_at=recorded_at,
        )
        review_comment = PullRequestReviewComment.objects.create(
            pull_request=pull_request,
            review=review,
            review_github_id=review.github_id,
            github_id=github_id * 10000,
            path="app.py",
            line=1,
            github_url=f"{pull_request.github_url}#discussion-{github_id * 10000}",
            github_created_at=recorded_at,
            github_updated_at=recorded_at,
        )
        return pull_request, comment, review, review_comment

    def request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request
