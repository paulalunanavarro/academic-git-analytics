from datetime import datetime, timezone

from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase

from apps.projects.models import Project
from apps.subjects.models import Subject
from apps.users.models import User

from .admin import (
    WorkflowAdmin,
    WorkflowArtifactAdmin,
    WorkflowJobAdmin,
    WorkflowRunAdmin,
    WorkflowStepAdmin,
)
from .models import (
    Repository,
    Workflow,
    WorkflowArtifact,
    WorkflowJob,
    WorkflowRun,
    WorkflowStep,
)


class ActionsProfessorAdminTests(TestCase):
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

        self.actions_a = self.create_actions("A", self.professor_a, 101)
        self.actions_b = self.create_actions("B", self.professor_b, 102)
        self.factory = RequestFactory()
        self.admin_cases = (
            (WorkflowAdmin, Workflow, "workflow"),
            (WorkflowRunAdmin, WorkflowRun, "run"),
            (WorkflowJobAdmin, WorkflowJob, "job"),
            (WorkflowStepAdmin, WorkflowStep, "step"),
            (WorkflowArtifactAdmin, WorkflowArtifact, "artifact"),
        )

    def test_each_professor_only_sees_actions_from_their_subjects(self):
        for admin_class, model, key in self.admin_cases:
            model_admin = admin_class(model, admin.site)
            for user, visible, hidden in (
                (self.professor_a, self.actions_a[key], self.actions_b[key]),
                (self.professor_b, self.actions_b[key], self.actions_a[key]),
            ):
                with self.subTest(model=model.__name__, user=user.username):
                    request = self.request(user)
                    queryset = model_admin.get_queryset(request)
                    self.assertIn(visible, queryset)
                    self.assertNotIn(hidden, queryset)
                    self.assertTrue(
                        model_admin.has_view_permission(request, visible)
                    )
                    self.assertFalse(
                        model_admin.has_view_permission(request, hidden)
                    )

    def test_superuser_sees_all_and_student_has_no_academic_access(self):
        for admin_class, model, _ in self.admin_cases:
            model_admin = admin_class(model, admin.site)
            with self.subTest(model=model.__name__):
                self.assertEqual(
                    model_admin.get_queryset(
                        self.request(self.superuser)
                    ).count(),
                    2,
                )
                student_request = self.request(self.student)
                self.assertFalse(
                    model_admin.has_module_permission(student_request)
                )
                self.assertFalse(
                    model_admin.get_queryset(student_request).exists()
                )

    def test_foreign_key_choices_are_scoped_to_professor(self):
        request = self.request(self.professor_a)
        cases = (
            (
                WorkflowAdmin(Workflow, admin.site),
                Workflow,
                "repository",
                self.actions_a["repository"],
            ),
            (
                WorkflowRunAdmin(WorkflowRun, admin.site),
                WorkflowRun,
                "repository",
                self.actions_a["repository"],
            ),
            (
                WorkflowRunAdmin(WorkflowRun, admin.site),
                WorkflowRun,
                "workflow",
                self.actions_a["workflow"],
            ),
            (
                WorkflowJobAdmin(WorkflowJob, admin.site),
                WorkflowJob,
                "workflow_run",
                self.actions_a["run"],
            ),
            (
                WorkflowStepAdmin(WorkflowStep, admin.site),
                WorkflowStep,
                "workflow_job",
                self.actions_a["job"],
            ),
            (
                WorkflowArtifactAdmin(WorkflowArtifact, admin.site),
                WorkflowArtifact,
                "workflow_run",
                self.actions_a["run"],
            ),
        )
        for model_admin, model, field_name, expected in cases:
            with self.subTest(model=model.__name__, field=field_name):
                field = model_admin.formfield_for_foreignkey(
                    model._meta.get_field(field_name),
                    request,
                )
                self.assertQuerySetEqual(field.queryset, [expected])

    def create_user(self, username, role):
        return User.objects.create_user(
            username=username,
            role=role,
            is_staff=True,
        )

    def create_actions(self, suffix, professor, github_id):
        subject = Subject.objects.create(
            name=f"Subject {suffix}",
            code=f"ACTIONS-{suffix}",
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
        timestamp = datetime(2026, 3, 1, tzinfo=timezone.utc)
        workflow = Workflow.objects.create(
            repository=repository,
            github_id=github_id * 10,
            name="CI",
            path=".github/workflows/ci.yml",
            state="active",
            github_url="https://api.github.com/actions/workflows/ci",
            github_created_at=timestamp,
            github_updated_at=timestamp,
        )
        base_url = f"https://api.github.com/actions/runs/{github_id}"
        workflow_run = WorkflowRun.objects.create(
            repository=repository,
            workflow=workflow,
            github_id=github_id * 100,
            display_title="CI run",
            run_number=1,
            run_attempt=1,
            event="push",
            status="completed",
            conclusion="success",
            workflow_github_id=workflow.github_id,
            head_branch="main",
            head_sha="a" * 40,
            github_created_at=timestamp,
            github_updated_at=timestamp,
            run_started_at=timestamp,
            github_url=base_url,
            html_url="https://github.com/actions/runs/1",
            jobs_url=f"{base_url}/jobs",
            logs_url=f"{base_url}/logs",
            artifacts_url=f"{base_url}/artifacts",
            cancel_url=f"{base_url}/cancel",
            rerun_url=f"{base_url}/rerun",
        )
        job = WorkflowJob.objects.create(
            workflow_run=workflow_run,
            github_id=github_id * 1000,
            name="tests",
            status="completed",
            conclusion="success",
            head_sha="a" * 40,
            started_at=timestamp,
            completed_at=timestamp,
            github_url="https://api.github.com/actions/jobs/1",
            html_url="https://github.com/actions/jobs/1",
        )
        step = WorkflowStep.objects.create(
            workflow_job=job,
            number=1,
            name="Run tests",
            status="completed",
            conclusion="success",
            started_at=timestamp,
            completed_at=timestamp,
        )
        artifact = WorkflowArtifact.objects.create(
            workflow_run=workflow_run,
            github_id=github_id * 10000,
            name="test-results",
            size_in_bytes=1024,
            expired=False,
            archive_download_url="https://api.github.com/actions/artifacts/1/zip",
            github_created_at=timestamp,
            github_updated_at=timestamp,
            expires_at=timestamp,
        )
        return {
            "repository": repository,
            "workflow": workflow,
            "run": workflow_run,
            "job": job,
            "step": step,
            "artifact": artifact,
        }

    def request(self, user):
        request = self.factory.get("/admin/")
        request.user = user
        return request
