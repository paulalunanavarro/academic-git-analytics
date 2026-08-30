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
        "issue comments, pull requests, reviews, and branches."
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
        self.stdout.write(
            self.style.SUCCESS("Sincronización completada correctamente.")
        )
