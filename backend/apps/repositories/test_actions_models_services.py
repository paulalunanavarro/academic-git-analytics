from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.github_api.services import GitHubRepositoryService
from apps.github_api.test_actions import (
    ActionsGitHubClient,
    artifact_payload,
    job_payload,
    run_payload,
    step_payload,
    workflow_payload,
)
from apps.projects.models import Project
from apps.subjects.models import Subject

from .models import (
    Workflow,
    WorkflowArtifact,
    WorkflowJob,
    WorkflowRun,
    WorkflowStep,
)
from .services import RepositorySyncService


class ActionsSyncServiceTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Continuous Integration",
            code="ACTIONS-SYNC",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="GitHub Actions synchronization",
            academic_year="2026-2027",
        )
        self.service = RepositorySyncService()

    def test_first_sync_persists_complete_actions_hierarchy(self):
        steps = [
            step_payload(number=1, name="Checkout"),
            step_payload(number=2, name="Install dependencies"),
            step_payload(number=3, name="Run tests", conclusion="failure"),
        ]

        result = self.persist(
            workflows=[workflow_payload()],
            runs=[run_payload(status="completed", conclusion="failure")],
            jobs_by_run={200: [job_payload(steps=steps)]},
            artifacts=[artifact_payload()],
        )

        self.assertEqual(result.workflows_created, 1)
        self.assertEqual(result.workflow_runs_created, 1)
        self.assertEqual(result.workflow_jobs_created, 1)
        self.assertEqual(result.workflow_steps_created, 3)
        self.assertEqual(result.workflow_artifacts_created, 1)
        workflow = Workflow.objects.get()
        workflow_run = WorkflowRun.objects.get()
        job = WorkflowJob.objects.get()
        artifact = WorkflowArtifact.objects.get()
        self.assertEqual(workflow.repository.workflows.count(), 1)
        self.assertEqual(workflow.runs.count(), 1)
        self.assertEqual(workflow_run.jobs.count(), 1)
        self.assertEqual(workflow_run.artifacts.count(), 1)
        self.assertEqual(job.steps.count(), 3)
        self.assertEqual(workflow_run.event, "push")
        self.assertEqual(workflow_run.head_branch, "main")
        self.assertEqual(workflow_run.head_sha, "a" * 40)
        self.assertEqual(workflow_run.actor_login, "alice")
        self.assertEqual(workflow_run.conclusion, "failure")
        self.assertEqual(job.runner_name, "GitHub Actions 1")
        self.assertEqual(job.labels, ["ubuntu-latest"])
        self.assertEqual(job.steps.get(number=3).conclusion, "failure")
        self.assertEqual(artifact.size_in_bytes, 1024)
        self.assertEqual(artifact.digest, "sha256:abc123")
        self.assertFalse(artifact.expired)

    def test_second_sync_updates_run_attempt_job_step_and_artifact(self):
        initial_steps = [
            step_payload(number=1, name="Checkout"),
            step_payload(number=2, name="Install dependencies"),
            step_payload(number=3, name="Run tests", conclusion="failure"),
        ]
        self.persist(
            workflows=[workflow_payload()],
            runs=[run_payload()],
            jobs_by_run={
                200: [
                    job_payload(
                        status="in_progress",
                        conclusion=None,
                        steps=initial_steps,
                    )
                ]
            },
            artifacts=[artifact_payload()],
        )
        successful_steps = [
            *initial_steps[:2],
            step_payload(number=3, name="Run tests", conclusion="success"),
        ]
        updated_artifact = artifact_payload(expired=True)
        updated_artifact["size_in_bytes"] = 2048

        result = self.persist(
            workflows=[workflow_payload(state="disabled_manually")],
            runs=[
                run_payload(
                    status="completed",
                    conclusion="failure",
                    run_attempt=2,
                )
            ],
            jobs_by_run={
                200: [
                    job_payload(
                        status="completed",
                        conclusion="success",
                        steps=successful_steps,
                    )
                ]
            },
            artifacts=[updated_artifact],
        )

        self.assertEqual(result.workflows_created, 0)
        self.assertEqual(result.workflow_runs_created, 0)
        self.assertEqual(result.workflow_jobs_created, 0)
        self.assertEqual(result.workflow_steps_created, 0)
        self.assertEqual(result.workflow_artifacts_created, 0)
        self.assertEqual(result.workflow_steps_updated, 3)
        self.assertEqual(Workflow.objects.count(), 1)
        self.assertEqual(WorkflowRun.objects.count(), 1)
        self.assertEqual(WorkflowJob.objects.count(), 1)
        self.assertEqual(WorkflowStep.objects.count(), 3)
        self.assertEqual(WorkflowArtifact.objects.count(), 1)
        workflow_run = WorkflowRun.objects.get()
        self.assertEqual(workflow_run.status, "completed")
        self.assertEqual(workflow_run.conclusion, "failure")
        self.assertEqual(workflow_run.run_attempt, 2)
        self.assertEqual(Workflow.objects.get().state, "disabled_manually")
        self.assertEqual(WorkflowJob.objects.get().conclusion, "success")
        self.assertEqual(
            WorkflowStep.objects.get(number=3).conclusion,
            "success",
        )
        artifact = WorkflowArtifact.objects.get()
        self.assertTrue(artifact.expired)
        self.assertEqual(artifact.size_in_bytes, 2048)

    def test_run_can_preserve_deleted_workflow_identity_without_fk(self):
        self.persist(
            workflows=[],
            runs=[run_payload(workflow_id=999)],
        )

        workflow_run = WorkflowRun.objects.get()
        self.assertIsNone(workflow_run.workflow)
        self.assertEqual(workflow_run.workflow_github_id, 999)

    def test_repository_without_actions_is_valid_and_does_not_delete_history(self):
        self.persist(
            workflows=[workflow_payload()],
            runs=[run_payload()],
            jobs_by_run={200: [job_payload()]},
            artifacts=[artifact_payload()],
        )

        result = self.persist()

        self.assertEqual(result.workflows_created, 0)
        self.assertEqual(result.workflow_runs_created, 0)
        self.assertEqual(result.workflow_jobs_created, 0)
        self.assertEqual(result.workflow_steps_created, 0)
        self.assertEqual(result.workflow_artifacts_created, 0)
        self.assertEqual(Workflow.objects.count(), 1)
        self.assertEqual(WorkflowRun.objects.count(), 1)
        self.assertEqual(WorkflowJob.objects.count(), 1)
        self.assertEqual(WorkflowStep.objects.count(), 1)
        self.assertEqual(WorkflowArtifact.objects.count(), 1)

    def test_database_constraints_prevent_duplicate_action_entities(self):
        self.persist(
            workflows=[workflow_payload()],
            runs=[run_payload()],
            jobs_by_run={200: [job_payload()]},
            artifacts=[artifact_payload()],
        )
        workflow = Workflow.objects.get()
        workflow_run = WorkflowRun.objects.get()
        job = WorkflowJob.objects.get()

        with self.assertRaises(IntegrityError), transaction.atomic():
            Workflow.objects.create(
                repository=workflow.repository,
                github_id=workflow.github_id,
                name="Duplicate",
                path=".github/workflows/duplicate.yml",
                state="active",
                github_url="https://api.github.com/workflows/duplicate",
                github_created_at=workflow.github_created_at,
                github_updated_at=workflow.github_updated_at,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkflowStep.objects.create(
                workflow_job=job,
                number=1,
                name="Duplicate",
                status="completed",
            )
        self.assertEqual(workflow_run.jobs.count(), 1)
        self.assertEqual(workflow_run.artifacts.count(), 1)

    def persist(
        self,
        *,
        workflows=(),
        runs=(),
        jobs_by_run=None,
        artifacts=(),
    ):
        snapshot = GitHubRepositoryService(
            ActionsGitHubClient(
                workflows=workflows,
                runs=runs,
                jobs_by_run=jobs_by_run,
                artifacts=artifacts,
            )
        ).fetch("owner", "repo")
        return self.service.persist(self.project, snapshot)
