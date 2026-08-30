from io import StringIO
import os
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.projects.models import Project
from apps.repositories.models import WorkflowRun
from apps.subjects.models import Subject

from .client import (
    GitHubAuthenticationError,
    GitHubClient,
    GitHubNotFoundError,
    GitHubPermissionError,
    GitHubRateLimitError,
)
from .services import GitHubRepositoryService
from .test_branches import BranchGitHubClient
from .tests import api_response


def workflow_payload(*, github_id=100, name="CI", state="active"):
    return {
        "id": github_id,
        "node_id": f"workflow-node-{github_id}",
        "name": name,
        "path": ".github/workflows/ci.yml",
        "state": state,
        "url": f"https://api.github.com/repos/owner/repo/actions/workflows/{github_id}",
        "html_url": f"https://github.com/owner/repo/actions/workflows/ci.yml",
        "badge_url": f"https://github.com/owner/repo/actions/workflows/ci.yml/badge.svg",
        "created_at": "2026-03-01T08:00:00Z",
        "updated_at": "2026-03-02T08:00:00Z",
    }


def run_payload(
    *,
    github_id=200,
    workflow_id=100,
    status="queued",
    conclusion=None,
    run_attempt=1,
    event="push",
    head_branch="main",
):
    base = f"https://api.github.com/repos/owner/repo/actions/runs/{github_id}"
    return {
        "id": github_id,
        "node_id": f"run-node-{github_id}",
        "name": "CI",
        "display_title": "Run the test suite",
        "run_number": 10,
        "run_attempt": run_attempt,
        "event": event,
        "status": status,
        "conclusion": conclusion,
        "workflow_id": workflow_id,
        "check_suite_id": 250,
        "check_suite_node_id": "check-suite-node",
        "head_branch": head_branch,
        "head_sha": "a" * 40,
        "actor": {"login": "alice", "id": 1, "type": "User"},
        "triggering_actor": {"login": "bob", "id": 2, "type": "User"},
        "created_at": "2026-03-02T08:00:00Z",
        "updated_at": "2026-03-02T08:05:00Z",
        "run_started_at": "2026-03-02T08:01:00Z",
        "url": base,
        "html_url": f"https://github.com/owner/repo/actions/runs/{github_id}",
        "jobs_url": f"{base}/jobs",
        "logs_url": f"{base}/logs",
        "artifacts_url": f"{base}/artifacts",
        "cancel_url": f"{base}/cancel",
        "rerun_url": f"{base}/rerun",
    }


def step_payload(
    *,
    number=1,
    name="Checkout",
    status="completed",
    conclusion="success",
):
    return {
        "number": number,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "started_at": "2026-03-02T08:01:00Z",
        "completed_at": "2026-03-02T08:02:00Z",
    }


def job_payload(
    *,
    github_id=300,
    status="completed",
    conclusion="failure",
    steps=None,
):
    return {
        "id": github_id,
        "node_id": f"job-node-{github_id}",
        "name": "tests",
        "status": status,
        "conclusion": conclusion,
        "head_sha": "a" * 40,
        "runner_id": 10,
        "runner_name": "GitHub Actions 1",
        "runner_group_id": 20,
        "runner_group_name": "GitHub Actions",
        "labels": ["ubuntu-latest"],
        "started_at": "2026-03-02T08:01:00Z",
        "completed_at": "2026-03-02T08:05:00Z",
        "url": f"https://api.github.com/repos/owner/repo/actions/jobs/{github_id}",
        "html_url": f"https://github.com/owner/repo/actions/runs/200/job/{github_id}",
        "steps": steps if steps is not None else [step_payload()],
    }


def artifact_payload(
    *,
    github_id=400,
    run_id=200,
    expired=False,
    digest="sha256:abc123",
):
    return {
        "id": github_id,
        "node_id": f"artifact-node-{github_id}",
        "name": "test-results",
        "size_in_bytes": 1024,
        "expired": expired,
        "digest": digest,
        "archive_download_url": (
            f"https://api.github.com/repos/owner/repo/actions/artifacts/{github_id}/zip"
        ),
        "created_at": "2026-03-02T08:05:00Z",
        "updated_at": "2026-03-02T08:05:00Z",
        "expires_at": "2026-06-01T08:05:00Z",
        "workflow_run": {"id": run_id},
    }


class ActionsGitHubClient(BranchGitHubClient):
    def __init__(
        self,
        *,
        workflows=(),
        runs=(),
        jobs_by_run=None,
        artifacts=(),
    ):
        super().__init__()
        self.workflows = tuple(workflows)
        self.runs = tuple(runs)
        self.jobs_by_run = jobs_by_run or {}
        self.artifacts = tuple(artifacts)

    def iter_workflows(self, owner, repository):
        return iter(self.workflows)

    def iter_workflow_runs(self, owner, repository):
        return iter(self.runs)

    def iter_workflow_jobs(self, owner, repository, run_id):
        return iter(self.jobs_by_run.get(run_id, ()))

    def iter_workflow_artifacts(self, owner, repository):
        return iter(self.artifacts)


class GitHubActionsClientTests(SimpleTestCase):
    def test_workflows_are_paginated_from_enveloped_payload(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                {"total_count": 2, "workflows": [workflow_payload()]},
                links={"next": {"url": "https://api.github.com/workflows?page=2"}},
            ),
            api_response(
                200,
                {"total_count": 2, "workflows": [workflow_payload(github_id=101)]},
            ),
        ]

        workflows = list(
            GitHubClient(None, session=session).iter_workflows("owner", "repo")
        )

        self.assertEqual([item["id"] for item in workflows], [100, 101])
        self.assertEqual(
            session.get.call_args_list[0].kwargs["params"],
            {"per_page": 100},
        )
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_runs_are_paginated_with_per_page_100(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                {"workflow_runs": [run_payload()]},
                links={"next": {"url": "https://api.github.com/runs?page=2"}},
            ),
            api_response(200, {"workflow_runs": [run_payload(github_id=201)]}),
        ]

        runs = list(
            GitHubClient(None, session=session).iter_workflow_runs("owner", "repo")
        )

        self.assertEqual([item["id"] for item in runs], [200, 201])
        self.assertEqual(
            session.get.call_args_list[0].kwargs["params"],
            {"per_page": 100},
        )

    def test_jobs_include_latest_attempt_filter_and_steps(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                {"jobs": [job_payload()]},
                links={"next": {"url": "https://api.github.com/jobs?page=2"}},
            ),
            api_response(200, {"jobs": [job_payload(github_id=301)]}),
        ]

        jobs = list(
            GitHubClient(None, session=session).iter_workflow_jobs(
                "owner", "repo", 200
            )
        )

        self.assertEqual([item["id"] for item in jobs], [300, 301])
        self.assertEqual(jobs[0]["steps"][0]["name"], "Checkout")
        self.assertEqual(
            session.get.call_args_list[0].kwargs["params"],
            {"per_page": 100, "filter": "latest"},
        )
        self.assertTrue(
            session.get.call_args_list[0].args[0].endswith("/runs/200/jobs")
        )
        self.assertIsNone(session.get.call_args_list[1].kwargs["params"])

    def test_artifacts_are_paginated_globally_without_downloading_them(self):
        session = Mock()
        session.get.side_effect = [
            api_response(
                200,
                {"artifacts": [artifact_payload()]},
                links={"next": {"url": "https://api.github.com/artifacts?page=2"}},
            ),
            api_response(
                200,
                {"artifacts": [artifact_payload(github_id=401)]},
            ),
        ]

        artifacts = list(
            GitHubClient(None, session=session).iter_workflow_artifacts(
                "owner", "repo"
            )
        )

        self.assertEqual([item["id"] for item in artifacts], [400, 401])
        self.assertEqual(session.get.call_count, 2)
        self.assertTrue(session.get.call_args_list[0].args[0].endswith("/actions/artifacts"))

    def test_empty_actions_collections_are_valid(self):
        cases = (
            ("iter_workflows", {"workflows": []}, ("owner", "repo")),
            ("iter_workflow_runs", {"workflow_runs": []}, ("owner", "repo")),
            ("iter_workflow_jobs", {"jobs": []}, ("owner", "repo", 200)),
            ("iter_workflow_artifacts", {"artifacts": []}, ("owner", "repo")),
        )
        for method_name, payload, arguments in cases:
            with self.subTest(method=method_name):
                session = Mock()
                session.get.return_value = api_response(200, payload)
                client = GitHubClient(None, session=session)
                self.assertEqual(list(getattr(client, method_name)(*arguments)), [])

    def test_actions_endpoints_reuse_specific_error_types(self):
        cases = (
            (401, {}, GitHubAuthenticationError),
            (403, {}, GitHubPermissionError),
            (404, {}, GitHubNotFoundError),
            (403, {"X-RateLimit-Remaining": "0"}, GitHubRateLimitError),
        )
        for status_code, headers, exception_class in cases:
            with self.subTest(status=status_code, exception=exception_class):
                session = Mock()
                session.get.return_value = api_response(
                    status_code,
                    {"message": "Actions request rejected"},
                    headers=headers,
                )
                with self.assertRaises(exception_class):
                    list(
                        GitHubClient(None, session=session).iter_workflows(
                            "owner", "repo"
                        )
                    )


class GitHubActionsNormalizationTests(SimpleTestCase):
    def test_normalizes_workflow_run_actor_branch_event_and_attempt(self):
        runs = [
            run_payload(status="completed", conclusion="success", run_attempt=2),
            run_payload(
                github_id=201,
                status="completed",
                conclusion="cancelled",
                event="workflow_dispatch",
                head_branch="feature/login",
            ),
            run_payload(
                github_id=202,
                status="completed",
                conclusion="timed_out",
            ),
        ]
        snapshot = GitHubRepositoryService(
            ActionsGitHubClient(workflows=[workflow_payload()], runs=runs)
        ).fetch("owner", "repo")

        first, cancelled, timed_out = snapshot.workflow_runs
        self.assertEqual(first.actor_login, "alice")
        self.assertEqual(first.triggering_actor_login, "bob")
        self.assertEqual(first.head_branch, "main")
        self.assertEqual(first.event, "push")
        self.assertEqual(first.run_attempt, 2)
        self.assertEqual(first.conclusion, "success")
        self.assertEqual(cancelled.conclusion, "cancelled")
        self.assertEqual(cancelled.head_branch, "feature/login")
        self.assertEqual(timed_out.conclusion, "timed_out")

    def test_normalizes_jobs_steps_artifacts_and_nullable_fields(self):
        nullable_run = run_payload()
        nullable_run.update(
            {
                "name": None,
                "conclusion": None,
                "head_branch": None,
                "actor": None,
                "triggering_actor": None,
                "run_started_at": None,
            }
        )
        nullable_job = job_payload(status="queued", conclusion=None, steps=[])
        nullable_job.update(
            {
                "runner_id": None,
                "runner_name": None,
                "runner_group_id": None,
                "runner_group_name": None,
                "started_at": None,
                "completed_at": None,
            }
        )
        artifact = artifact_payload(digest=None)
        artifact["expires_at"] = None
        snapshot = GitHubRepositoryService(
            ActionsGitHubClient(
                workflows=[workflow_payload()],
                runs=[nullable_run],
                jobs_by_run={200: [nullable_job]},
                artifacts=[artifact],
            )
        ).fetch("owner", "repo")

        run = snapshot.workflow_runs[0]
        job = snapshot.workflow_jobs[0]
        stored_artifact = snapshot.workflow_artifacts[0]
        self.assertIsNone(run.actor_login)
        self.assertIsNone(run.head_branch)
        self.assertIsNone(job.runner_id)
        self.assertEqual(job.steps, ())
        self.assertIsNone(stored_artifact.digest)
        self.assertIsNone(stored_artifact.expires_at)

    def test_job_payload_steps_are_normalized_without_additional_requests(self):
        steps = [
            step_payload(number=1, name="Checkout"),
            step_payload(number=2, name="Install dependencies"),
            step_payload(number=3, name="Run tests", conclusion="failure"),
        ]
        snapshot = GitHubRepositoryService(
            ActionsGitHubClient(
                workflows=[workflow_payload()],
                runs=[run_payload(status="completed", conclusion="failure")],
                jobs_by_run={200: [job_payload(steps=steps)]},
            )
        ).fetch("owner", "repo")

        self.assertEqual(
            [step.name for step in snapshot.workflow_jobs[0].steps],
            ["Checkout", "Install dependencies", "Run tests"],
        )
        self.assertEqual(snapshot.workflow_jobs[0].steps[-1].conclusion, "failure")


class GitHubActionsSyncCommandTests(TestCase):
    def setUp(self):
        subject = Subject.objects.create(
            name="Actions command",
            code="ACTIONS-COMMAND",
            academic_year="2026-2027",
        )
        self.project = Project.objects.create(
            subject=subject,
            title="Actions command",
            academic_year="2026-2027",
        )

    def test_command_reports_actions_and_remains_idempotent(self):
        client = ActionsGitHubClient(
            workflows=[workflow_payload()],
            runs=[run_payload(status="completed", conclusion="success")],
            jobs_by_run={200: [job_payload(conclusion="success")]},
            artifacts=[artifact_payload()],
        )
        first_output = StringIO()
        second_output = StringIO()
        command_path = (
            "apps.github_api.management.commands."
            "sync_github_repository.GitHubClient"
        )

        with (
            patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}),
            patch(command_path, return_value=client),
        ):
            for output in (first_output, second_output):
                call_command(
                    "sync_github_repository",
                    "owner",
                    "repo",
                    project=self.project.pk,
                    stdout=output,
                )

        self.assertEqual(WorkflowRun.objects.count(), 1)
        self.assertIn("Workflows obtenidos: 1", first_output.getvalue())
        self.assertIn("Workflow runs creadas: 1", first_output.getvalue())
        self.assertIn("Workflow steps obtenidos: 1", first_output.getvalue())
        self.assertIn("Workflow runs creadas: 0", second_output.getvalue())
        self.assertIn("Workflow runs actualizadas: 1", second_output.getvalue())
