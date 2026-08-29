from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Commit, Contributor, Issue, IssueComment, Repository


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
    issues_created: int
    issues_updated: int
    issue_comments_created: int
    issue_comments_updated: int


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
        issues, issues_created, issues_updated = self._upsert_issues(
            repository, snapshot.issues
        )
        issue_comments_created, issue_comments_updated = (
            self._upsert_issue_comments(issues, snapshot.issue_comments)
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
            issues_created=issues_created,
            issues_updated=issues_updated,
            issue_comments_created=issue_comments_created,
            issue_comments_updated=issue_comments_updated,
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

    def _upsert_issues(self, repository, issues):
        by_number = {}
        created_count = 0
        updated_count = 0

        for data in issues:
            issue, created = Issue.objects.update_or_create(
                repository=repository,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "number": data.number,
                    "title": data.title,
                    "body": data.body,
                    "state": data.state,
                    "state_reason": data.state_reason,
                    "locked": data.locked,
                    "author_login": data.author_login,
                    "author_github_id": data.author_github_id,
                    "author_type": data.author_type,
                    "author_association": data.author_association,
                    "comments_count": data.comments_count,
                    "labels": data.labels,
                    "assignees": data.assignees,
                    "milestone": data.milestone,
                    "reactions": data.reactions,
                    "github_url": data.github_url,
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                    "github_closed_at": data.github_closed_at,
                },
            )
            by_number[data.number] = issue
            if created:
                created_count += 1
            else:
                updated_count += 1

        return by_number, created_count, updated_count

    def _upsert_issue_comments(self, issues, comments):
        created_count = 0
        updated_count = 0

        for data in comments:
            issue = issues.get(data.issue_number)
            if issue is None:
                continue
            _, created = IssueComment.objects.update_or_create(
                issue=issue,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "body": data.body,
                    "author_login": data.author_login,
                    "author_github_id": data.author_github_id,
                    "author_type": data.author_type,
                    "author_association": data.author_association,
                    "reactions": data.reactions,
                    "github_url": data.github_url,
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                },
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

        return created_count, updated_count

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
