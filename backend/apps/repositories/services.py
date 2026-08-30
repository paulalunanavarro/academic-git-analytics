from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (
    Branch,
    Commit,
    Contributor,
    GitHubRepositoryStatistics,
    Issue,
    IssueComment,
    PullRequest,
    PullRequestComment,
    PullRequestReview,
    PullRequestReviewComment,
    Repository,
    Workflow,
    WorkflowArtifact,
    WorkflowJob,
    WorkflowRun,
    WorkflowStep,
)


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
    pull_requests_created: int
    pull_requests_updated: int
    pull_request_comments_created: int
    pull_request_comments_updated: int
    pull_request_reviews_created: int
    pull_request_reviews_updated: int
    pull_request_review_comments_created: int
    pull_request_review_comments_updated: int
    branches_created: int
    branches_updated: int
    workflows_created: int
    workflows_updated: int
    workflow_runs_created: int
    workflow_runs_updated: int
    workflow_jobs_created: int
    workflow_jobs_updated: int
    workflow_steps_created: int
    workflow_steps_updated: int
    workflow_artifacts_created: int
    workflow_artifacts_updated: int
    repository_statistics_created: int
    repository_statistics_updated: int


class RepositorySyncService:
    @transaction.atomic
    def persist(self, project, snapshot):
        synced_at = timezone.now()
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
        pull_requests, pull_requests_created, pull_requests_updated = (
            self._upsert_pull_requests(repository, snapshot.pull_requests)
        )
        pull_request_comments_created, pull_request_comments_updated = (
            self._upsert_pull_request_comments(
                pull_requests, snapshot.pull_request_comments
            )
        )
        reviews, pull_request_reviews_created, pull_request_reviews_updated = (
            self._upsert_pull_request_reviews(
                pull_requests, snapshot.pull_request_reviews
            )
        )
        (
            pull_request_review_comments_created,
            pull_request_review_comments_updated,
        ) = self._upsert_pull_request_review_comments(
            pull_requests,
            reviews,
            snapshot.pull_request_review_comments,
        )
        branches_created, branches_updated = self._upsert_branches(
            repository,
            snapshot.branches,
            synced_at,
        )
        workflows, workflows_created, workflows_updated = (
            self._upsert_workflows(repository, snapshot.workflows)
        )
        workflow_runs, workflow_runs_created, workflow_runs_updated = (
            self._upsert_workflow_runs(
                repository,
                workflows,
                snapshot.workflow_runs,
            )
        )
        (
            workflow_jobs_created,
            workflow_jobs_updated,
            workflow_steps_created,
            workflow_steps_updated,
        ) = self._upsert_workflow_jobs(
            workflow_runs,
            snapshot.workflow_jobs,
        )
        (
            workflow_artifacts_created,
            workflow_artifacts_updated,
        ) = self._upsert_workflow_artifacts(
            repository,
            workflow_runs,
            snapshot.workflow_artifacts,
        )
        (
            repository_statistics_created,
            repository_statistics_updated,
        ) = self._upsert_repository_statistics(
            repository,
            snapshot.repository_statistics,
            synced_at,
        )

        repository.last_sync = synced_at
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
            pull_requests_created=pull_requests_created,
            pull_requests_updated=pull_requests_updated,
            pull_request_comments_created=pull_request_comments_created,
            pull_request_comments_updated=pull_request_comments_updated,
            pull_request_reviews_created=pull_request_reviews_created,
            pull_request_reviews_updated=pull_request_reviews_updated,
            pull_request_review_comments_created=(
                pull_request_review_comments_created
            ),
            pull_request_review_comments_updated=(
                pull_request_review_comments_updated
            ),
            branches_created=branches_created,
            branches_updated=branches_updated,
            workflows_created=workflows_created,
            workflows_updated=workflows_updated,
            workflow_runs_created=workflow_runs_created,
            workflow_runs_updated=workflow_runs_updated,
            workflow_jobs_created=workflow_jobs_created,
            workflow_jobs_updated=workflow_jobs_updated,
            workflow_steps_created=workflow_steps_created,
            workflow_steps_updated=workflow_steps_updated,
            workflow_artifacts_created=workflow_artifacts_created,
            workflow_artifacts_updated=workflow_artifacts_updated,
            repository_statistics_created=repository_statistics_created,
            repository_statistics_updated=repository_statistics_updated,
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

    def _upsert_pull_requests(self, repository, pull_requests):
        by_number = {}
        created_count = 0
        updated_count = 0

        for data in pull_requests:
            pull_request, created = PullRequest.objects.update_or_create(
                repository=repository,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "number": data.number,
                    "title": data.title,
                    "body": data.body,
                    "state": data.state,
                    "locked": data.locked,
                    "draft": data.draft,
                    "merged": data.merged,
                    "mergeable": data.mergeable,
                    "mergeable_state": data.mergeable_state,
                    "rebaseable": data.rebaseable,
                    "author_login": data.author_login,
                    "author_github_id": data.author_github_id,
                    "author_type": data.author_type,
                    "author_association": data.author_association,
                    "merged_by_login": data.merged_by_login,
                    "merged_by_github_id": data.merged_by_github_id,
                    "merge_commit_sha": data.merge_commit_sha,
                    "head_ref": data.head_ref,
                    "head_sha": data.head_sha,
                    "head_repository_full_name": (
                        data.head_repository_full_name
                    ),
                    "base_ref": data.base_ref,
                    "base_sha": data.base_sha,
                    "base_repository_full_name": (
                        data.base_repository_full_name
                    ),
                    "commits_count": data.commits_count,
                    "additions": data.additions,
                    "deletions": data.deletions,
                    "changed_files": data.changed_files,
                    "comments_count": data.comments_count,
                    "review_comments_count": data.review_comments_count,
                    "labels": data.labels,
                    "assignees": data.assignees,
                    "requested_reviewers": data.requested_reviewers,
                    "requested_teams": data.requested_teams,
                    "milestone": data.milestone,
                    "github_url": data.github_url,
                    "diff_url": data.diff_url,
                    "patch_url": data.patch_url,
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                    "github_closed_at": data.github_closed_at,
                    "github_merged_at": data.github_merged_at,
                },
            )
            by_number[data.number] = pull_request
            if created:
                created_count += 1
            else:
                updated_count += 1

        return by_number, created_count, updated_count

    def _upsert_pull_request_comments(self, pull_requests, comments):
        created_count = 0
        updated_count = 0

        for data in comments:
            pull_request = pull_requests.get(data.pull_request_number)
            if pull_request is None:
                continue
            _, created = PullRequestComment.objects.update_or_create(
                pull_request=pull_request,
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

    def _upsert_pull_request_reviews(self, pull_requests, reviews):
        by_identity = {}
        created_count = 0
        updated_count = 0

        for data in reviews:
            pull_request = pull_requests.get(data.pull_request_number)
            if pull_request is None:
                continue
            review, created = PullRequestReview.objects.update_or_create(
                pull_request=pull_request,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "author_login": data.author_login,
                    "author_github_id": data.author_github_id,
                    "author_type": data.author_type,
                    "author_association": data.author_association,
                    "body": data.body,
                    "state": data.state,
                    "commit_id": data.commit_id,
                    "submitted_at": data.submitted_at,
                    "github_url": data.github_url,
                },
            )
            by_identity[(data.pull_request_number, data.github_id)] = review
            if created:
                created_count += 1
            else:
                updated_count += 1

        return by_identity, created_count, updated_count

    def _upsert_pull_request_review_comments(
        self, pull_requests, reviews, comments
    ):
        created_count = 0
        updated_count = 0

        for data in comments:
            pull_request = pull_requests.get(data.pull_request_number)
            if pull_request is None:
                continue
            review = None
            if data.review_github_id is not None:
                review = reviews.get(
                    (data.pull_request_number, data.review_github_id)
                )
            _, created = PullRequestReviewComment.objects.update_or_create(
                pull_request=pull_request,
                github_id=data.github_id,
                defaults={
                    "review": review,
                    "review_github_id": data.review_github_id,
                    "node_id": data.node_id,
                    "body": data.body,
                    "author_login": data.author_login,
                    "author_github_id": data.author_github_id,
                    "author_type": data.author_type,
                    "author_association": data.author_association,
                    "commit_id": data.commit_id,
                    "original_commit_id": data.original_commit_id,
                    "path": data.path,
                    "diff_hunk": data.diff_hunk,
                    "position": data.position,
                    "original_position": data.original_position,
                    "line": data.line,
                    "original_line": data.original_line,
                    "side": data.side,
                    "start_line": data.start_line,
                    "original_start_line": data.original_start_line,
                    "start_side": data.start_side,
                    "in_reply_to_github_id": (
                        data.in_reply_to_github_id
                    ),
                    "subject_type": data.subject_type,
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

    def _upsert_branches(self, repository, branches, synced_at):
        Branch.objects.filter(
            repository=repository,
            is_default=True,
        ).exclude(name=repository.default_branch).update(
            is_default=False,
            updated_at=synced_at,
        )

        created_count = 0
        updated_count = 0
        for data in branches:
            _, created = Branch.objects.update_or_create(
                repository=repository,
                name=data.name,
                defaults={
                    "head_sha": data.head_sha,
                    "head_commit_url": data.head_commit_url,
                    "protected": data.protected,
                    "is_default": data.name == repository.default_branch,
                    "protection": data.protection,
                    "protection_url": data.protection_url,
                    "last_synced_at": synced_at,
                },
            )
            if created:
                created_count += 1
            else:
                updated_count += 1

        return created_count, updated_count

    def _upsert_workflows(self, repository, workflows):
        instances = {}
        created_count = 0
        updated_count = 0
        for data in workflows:
            workflow, created = Workflow.objects.update_or_create(
                repository=repository,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "name": data.name,
                    "path": data.path,
                    "state": data.state,
                    "github_url": data.github_url,
                    "html_url": data.html_url,
                    "badge_url": data.badge_url,
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                },
            )
            instances[data.github_id] = workflow
            if created:
                created_count += 1
            else:
                updated_count += 1
        return instances, created_count, updated_count

    def _upsert_workflow_runs(self, repository, workflows, runs):
        instances = {}
        created_count = 0
        updated_count = 0
        for data in runs:
            workflow = workflows.get(data.workflow_github_id)
            if workflow is None:
                workflow = Workflow.objects.filter(
                    repository=repository,
                    github_id=data.workflow_github_id,
                ).first()
            workflow_run, created = WorkflowRun.objects.update_or_create(
                repository=repository,
                github_id=data.github_id,
                defaults={
                    "workflow": workflow,
                    "node_id": data.node_id,
                    "name": data.name,
                    "display_title": data.display_title,
                    "run_number": data.run_number,
                    "run_attempt": data.run_attempt,
                    "event": data.event,
                    "status": data.status,
                    "conclusion": data.conclusion,
                    "workflow_github_id": data.workflow_github_id,
                    "check_suite_id": data.check_suite_id,
                    "check_suite_node_id": data.check_suite_node_id,
                    "head_branch": data.head_branch,
                    "head_sha": data.head_sha,
                    "actor_login": data.actor_login,
                    "actor_github_id": data.actor_github_id,
                    "triggering_actor_login": (
                        data.triggering_actor_login
                    ),
                    "triggering_actor_github_id": (
                        data.triggering_actor_github_id
                    ),
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                    "run_started_at": data.run_started_at,
                    "github_url": data.github_url,
                    "html_url": data.html_url,
                    "jobs_url": data.jobs_url,
                    "logs_url": data.logs_url,
                    "artifacts_url": data.artifacts_url,
                    "cancel_url": data.cancel_url,
                    "rerun_url": data.rerun_url,
                },
            )
            instances[data.github_id] = workflow_run
            if created:
                created_count += 1
            else:
                updated_count += 1
        return instances, created_count, updated_count

    def _upsert_workflow_jobs(self, workflow_runs, jobs):
        jobs_created = 0
        jobs_updated = 0
        steps_created = 0
        steps_updated = 0
        for data in jobs:
            workflow_run = workflow_runs.get(data.workflow_run_github_id)
            if workflow_run is None:
                raise RepositorySyncError(
                    "Workflow job references a run that was not returned by "
                    "GitHub."
                )
            workflow_job, created = WorkflowJob.objects.update_or_create(
                workflow_run=workflow_run,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "name": data.name,
                    "status": data.status,
                    "conclusion": data.conclusion,
                    "head_sha": data.head_sha,
                    "runner_id": data.runner_id,
                    "runner_name": data.runner_name,
                    "runner_group_id": data.runner_group_id,
                    "runner_group_name": data.runner_group_name,
                    "labels": data.labels,
                    "started_at": data.started_at,
                    "completed_at": data.completed_at,
                    "github_url": data.github_url,
                    "html_url": data.html_url,
                },
            )
            if created:
                jobs_created += 1
            else:
                jobs_updated += 1

            for step_data in data.steps:
                _, step_created = WorkflowStep.objects.update_or_create(
                    workflow_job=workflow_job,
                    number=step_data.number,
                    defaults={
                        "name": step_data.name,
                        "status": step_data.status,
                        "conclusion": step_data.conclusion,
                        "started_at": step_data.started_at,
                        "completed_at": step_data.completed_at,
                    },
                )
                if step_created:
                    steps_created += 1
                else:
                    steps_updated += 1

        return jobs_created, jobs_updated, steps_created, steps_updated

    def _upsert_workflow_artifacts(
        self,
        repository,
        workflow_runs,
        artifacts,
    ):
        created_count = 0
        updated_count = 0
        for data in artifacts:
            workflow_run = workflow_runs.get(data.workflow_run_github_id)
            if workflow_run is None:
                workflow_run = WorkflowRun.objects.filter(
                    repository=repository,
                    github_id=data.workflow_run_github_id,
                ).first()
            if workflow_run is None:
                raise RepositorySyncError(
                    "Workflow artifact references a run that was not returned "
                    "by GitHub."
                )
            _, created = WorkflowArtifact.objects.update_or_create(
                workflow_run=workflow_run,
                github_id=data.github_id,
                defaults={
                    "node_id": data.node_id,
                    "name": data.name,
                    "size_in_bytes": data.size_in_bytes,
                    "expired": data.expired,
                    "digest": data.digest,
                    "archive_download_url": data.archive_download_url,
                    "github_created_at": data.github_created_at,
                    "github_updated_at": data.github_updated_at,
                    "expires_at": data.expires_at,
                },
            )
            if created:
                created_count += 1
            else:
                updated_count += 1
        return created_count, updated_count

    def _upsert_repository_statistics(
        self,
        repository,
        statistics_data,
        synced_at,
    ):
        if statistics_data is None:
            return 0, 0

        statistics, created = GitHubRepositoryStatistics.objects.get_or_create(
            repository=repository,
            defaults={"last_synced_at": synced_at},
        )
        update_fields = {"last_synced_at", "updated_at"}
        blocks = {
            "commit_activity": statistics_data.commit_activity,
            "code_frequency": statistics_data.code_frequency,
            "contributor_activity": statistics_data.contributor_activity,
            "participation": statistics_data.participation,
            "punch_card": statistics_data.punch_card,
        }
        for field, block in blocks.items():
            if block.payload is not None:
                setattr(statistics, field, block.payload)
                update_fields.add(field)

        if all(block.payload is not None for block in blocks.values()):
            statistics.source_default_branch_sha = (
                statistics_data.source_default_branch_sha
            )
            update_fields.add("source_default_branch_sha")

        statistics.last_synced_at = synced_at
        statistics.save(update_fields=sorted(update_fields))
        return (1, 0) if created else (0, 1)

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
