from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Commit, Contributor, Repository


class RepositorySyncError(Exception):
    pass


@dataclass(frozen=True)
class RepositorySyncResult:
    repository: Repository
    repository_created: bool
    contributors_created: int
    contributors_updated: int
    commits_created: int
    commits_existing: int


class RepositorySyncService:
    @transaction.atomic
    def persist(self, project, snapshot):
        repository, repository_created = self._upsert_repository(
            project, snapshot.repository
        )
        contributors, created_count, updated_count = self._upsert_contributors(
            repository, snapshot.contributors
        )
        commits_created, commits_existing = self._upsert_commits(
            repository, contributors, snapshot.commits
        )

        repository.last_sync = timezone.now()
        repository.save(update_fields=["last_sync", "updated_at"])

        return RepositorySyncResult(
            repository=repository,
            repository_created=repository_created,
            contributors_created=created_count,
            contributors_updated=updated_count,
            commits_created=commits_created,
            commits_existing=commits_existing,
        )

    def _upsert_repository(self, project, data):
        matches = list(
            Repository.objects.filter(
                Q(github_id=data.github_id)
                | Q(github_url=data.github_url)
                | (Q(owner__iexact=data.owner) & Q(name__iexact=data.name))
            ).distinct()
        )
        if len(matches) > 1:
            raise RepositorySyncError(
                "GitHub identifiers match more than one local repository."
            )

        if matches:
            repository = matches[0]
            if repository.project_id != project.id:
                raise RepositorySyncError(
                    f"Repository {repository} already belongs to project "
                    f"{repository.project_id}."
                )
            created = False
        else:
            repository = Repository(project=project)
            created = True

        repository.name = data.name
        repository.github_url = data.github_url
        repository.github_id = data.github_id
        repository.owner = data.owner
        repository.default_branch = data.default_branch
        repository.save()
        return repository, created

    def _upsert_contributors(self, repository, contributors):
        by_identity = {}
        created_count = 0
        updated_count = 0

        for data in contributors:
            identity = self._contributor_key(data)
            if identity is None:
                continue

            identity_type, identity_value = identity
            lookup = {"repository": repository}
            if identity_type == "username":
                lookup["github_username__iexact"] = identity_value
            elif identity_type == "email":
                lookup.update(
                    github_username__isnull=True,
                    email__iexact=identity_value,
                )
            else:
                lookup.update(
                    github_username__isnull=True,
                    email="",
                    display_name__iexact=identity_value,
                )

            contributor = Contributor.objects.filter(**lookup).first()
            if contributor is None:
                contributor = Contributor(
                    repository=repository,
                    github_username=data.github_username,
                )
                created_count += 1
            else:
                contributor.github_username = data.github_username
                updated_count += 1

            contributor.display_name = data.display_name
            contributor.email = data.email
            contributor.avatar_url = data.avatar_url
            if data.synthetic_student_id is not None:
                contributor.synthetic_student_id = data.synthetic_student_id
            contributor.save()
            by_identity[identity] = contributor

        return by_identity, created_count, updated_count

    def _upsert_commits(self, repository, contributors, commits):
        created_count = 0
        existing_count = 0

        for data in commits:
            contributor = None
            identity = self._commit_contributor_key(data)
            if identity:
                contributor = contributors.get(identity)

            _, created = Commit.objects.update_or_create(
                repository=repository,
                sha=data.sha,
                defaults={
                    "contributor": contributor,
                    "message": data.message,
                    "author_name": data.author_name,
                    "author_email": data.author_email,
                    "committed_at": data.committed_at,
                    "additions": data.additions,
                    "deletions": data.deletions,
                    "files_changed": data.files_changed,
                },
            )
            if created:
                created_count += 1
            else:
                existing_count += 1

        return created_count, existing_count

    def _contributor_key(self, contributor):
        if contributor.github_username:
            return ("username", contributor.github_username.casefold())
        if contributor.email:
            return ("email", contributor.email.casefold())
        if contributor.display_name:
            return ("name", contributor.display_name.casefold())
        return None

    def _commit_contributor_key(self, commit):
        if commit.contributor_username:
            return ("username", commit.contributor_username.casefold())
        if commit.author_email:
            return ("email", commit.author_email.casefold())
        if commit.author_name:
            return ("name", commit.author_name.casefold())
        return None
