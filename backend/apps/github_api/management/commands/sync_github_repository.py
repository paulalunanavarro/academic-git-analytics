import os

from django.core.management.base import BaseCommand, CommandError

from apps.github_api.client import GitHubAPIError, GitHubClient
from apps.github_api.services import (
    AcademicContextMismatchError,
    GitHubRepositoryService,
    validate_repository_academic_context,
)
from apps.projects.models import Project
from apps.repositories.services import RepositorySyncError, RepositorySyncService


class Command(BaseCommand):
    help = (
        "Synchronize a GitHub repository, contributors, commits, issues, "
        "issue comments, pull requests, reviews, branches, Actions data, and "
        "official repository statistics."
    )

    def add_arguments(self, parser):
        parser.add_argument("owner", help="GitHub repository owner")
        parser.add_argument("repository", help="GitHub repository name")
        parser.add_argument(
            "--project",
            type=int,
            required=True,
            help="ID of the existing Project to associate with the repository",
        )

    def handle(self, *args, **options):
        owner = options["owner"].strip()
        repository_name = options["repository"].strip()
        if not owner or not repository_name:
            raise CommandError("Owner and repository must not be empty.")

        try:
            project = Project.objects.get(pk=options["project"])
        except Project.DoesNotExist as exc:
            raise CommandError(
                f"Project with id {options['project']} does not exist."
            ) from exc

        token = os.getenv("GITHUB_TOKEN")
        if not token:
            raise CommandError(
                "GITHUB_TOKEN is not configured in the environment."
            )

        github_service = GitHubRepositoryService(GitHubClient(token=token))
        try:
            repository_data = github_service.fetch_repository(owner, repository_name)
            synthetic_manifest = github_service.fetch_synthetic_manifest(
                owner,
                repository_name,
                ref=repository_data.default_branch,
            )
            validate_repository_academic_context(
                project,
                repository_data,
                (
                    synthetic_manifest.academic_context
                    if synthetic_manifest
                    else None
                ),
            )
            snapshot = github_service.fetch(
                owner,
                repository_name,
                repository_data=repository_data,
                synthetic_identities=(
                    synthetic_manifest.identities
                    if synthetic_manifest
                    else ()
                ),
            )
            result = RepositorySyncService().persist(project, snapshot)
        except (
            AcademicContextMismatchError,
            GitHubAPIError,
            RepositorySyncError,
        ) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            f"Repositorio encontrado: {snapshot.repository.owner}/"
            f"{snapshot.repository.name}\n"
        )
        self.stdout.write(f"Contributors obtenidos: {len(snapshot.contributors)}")
        self.stdout.write(f"Commits obtenidos: {len(snapshot.commits)}\n")
        self.stdout.write(f"Issues obtenidas: {len(snapshot.issues)}")
        self.stdout.write(
            f"Comentarios de Issues obtenidos: {len(snapshot.issue_comments)}\n"
        )
        self.stdout.write(
            f"Pull Requests obtenidos: {len(snapshot.pull_requests)}"
        )
        self.stdout.write(
            "Comentarios de PR obtenidos: "
            f"{len(snapshot.pull_request_comments)}"
        )
        self.stdout.write(
            f"Reviews obtenidas: {len(snapshot.pull_request_reviews)}"
        )
        self.stdout.write(
            "Comentarios de review obtenidos: "
            f"{len(snapshot.pull_request_review_comments)}\n"
        )
        self.stdout.write(f"Branches obtenidas: {len(snapshot.branches)}\n")
        self.stdout.write(f"Workflows obtenidos: {len(snapshot.workflows)}")
        self.stdout.write(f"Workflow runs obtenidas: {len(snapshot.workflow_runs)}")
        self.stdout.write(f"Workflow jobs obtenidos: {len(snapshot.workflow_jobs)}")
        self.stdout.write(
            "Workflow steps obtenidos: "
            f"{sum(len(job.steps) for job in snapshot.workflow_jobs)}"
        )
        self.stdout.write(
            f"Workflow artifacts obtenidos: {len(snapshot.workflow_artifacts)}\n"
        )
        self.stdout.write("Repository statistics:")
        statistics = snapshot.repository_statistics
        for label, block in (
            ("Commit activity", statistics.commit_activity),
            ("Code frequency", statistics.code_frequency),
            ("Contributor activity", statistics.contributor_activity),
            ("Participation", statistics.participation),
            ("Punch card", statistics.punch_card),
        ):
            self.stdout.write(
                f"  {label}: {self._statistics_status(block)}"
            )
        self.stdout.write("Repository guardado: 1")
        self.stdout.write(
            f"Contributors creados: {result.contributors_created}"
        )
        self.stdout.write(
            f"Contributors actualizados: {result.contributors_updated}"
        )
        self.stdout.write(f"Commits creados: {result.commits_created}")
        self.stdout.write(f"Commits existentes: {result.commits_existing}\n")
        self.stdout.write(f"Issues creadas: {result.issues_created}")
        self.stdout.write(f"Issues actualizadas: {result.issues_updated}")
        self.stdout.write(
            "Comentarios de Issues creados: "
            f"{result.issue_comments_created}"
        )
        self.stdout.write(
            "Comentarios de Issues actualizados: "
            f"{result.issue_comments_updated}\n"
        )
        self.stdout.write(
            f"Pull Requests creados: {result.pull_requests_created}"
        )
        self.stdout.write(
            f"Pull Requests actualizados: {result.pull_requests_updated}"
        )
        self.stdout.write(
            "Comentarios de PR creados: "
            f"{result.pull_request_comments_created}"
        )
        self.stdout.write(
            "Comentarios de PR actualizados: "
            f"{result.pull_request_comments_updated}"
        )
        self.stdout.write(
            f"Reviews creadas: {result.pull_request_reviews_created}"
        )
        self.stdout.write(
            f"Reviews actualizadas: {result.pull_request_reviews_updated}"
        )
        self.stdout.write(
            "Comentarios de review creados: "
            f"{result.pull_request_review_comments_created}"
        )
        self.stdout.write(
            "Comentarios de review actualizados: "
            f"{result.pull_request_review_comments_updated}\n"
        )
        self.stdout.write(f"Branches creadas: {result.branches_created}")
        self.stdout.write(f"Branches actualizadas: {result.branches_updated}\n")
        self.stdout.write(f"Workflows creados: {result.workflows_created}")
        self.stdout.write(f"Workflows actualizados: {result.workflows_updated}")
        self.stdout.write(
            f"Workflow runs creadas: {result.workflow_runs_created}"
        )
        self.stdout.write(
            f"Workflow runs actualizadas: {result.workflow_runs_updated}"
        )
        self.stdout.write(
            f"Workflow jobs creados: {result.workflow_jobs_created}"
        )
        self.stdout.write(
            f"Workflow jobs actualizados: {result.workflow_jobs_updated}"
        )
        self.stdout.write(
            f"Workflow steps creados: {result.workflow_steps_created}"
        )
        self.stdout.write(
            f"Workflow steps actualizados: {result.workflow_steps_updated}"
        )
        self.stdout.write(
            "Workflow artifacts creados: "
            f"{result.workflow_artifacts_created}"
        )
        self.stdout.write(
            "Workflow artifacts actualizados: "
            f"{result.workflow_artifacts_updated}\n"
        )
        self.stdout.write(
            "Repository statistics creadas: "
            f"{result.repository_statistics_created}"
        )
        self.stdout.write(
            "Repository statistics actualizadas: "
            f"{result.repository_statistics_updated}\n"
        )
        self.stdout.write(
            self.style.SUCCESS("Sincronización completada correctamente.")
        )

    def _statistics_status(self, block):
        if block.state == "available":
            return "updated"
        if block.state == "empty":
            return "updated (GitHub 204: no content)"
        if block.state == "pending":
            return "pending (GitHub 202 after bounded retries)"
        detail = f": {block.detail}" if block.detail else ""
        return f"unavailable (GitHub {block.http_status}{detail})"
