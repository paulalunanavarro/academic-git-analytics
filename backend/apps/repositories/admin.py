from django.contrib import admin

from apps.projects.models import Project
from apps.users.admin_mixins import ProfessorScopedAdminMixin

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


@admin.register(Repository)
class RepositoryAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "project__subject__professors"
    list_display = ("name", "owner", "project", "github_id", "last_sync")
    search_fields = (
        "name",
        "owner",
        "github_url",
        "github_id",
        "project__title",
    )
    list_filter = (
        ("project", admin.RelatedOnlyFieldListFilter),
        "last_sync",
    )
    ordering = ("owner", "name")
    list_select_related = ("project",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "project":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Project.objects.all(),
                "subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Contributor)
class ContributorAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "display_name",
        "github_username",
        "email",
        "synthetic_student_id",
    )
    search_fields = (
        "github_username",
        "display_name",
        "email",
        "synthetic_student_id",
        "repository__name",
        "repository__owner",
    )
    list_filter = (("repository", admin.RelatedOnlyFieldListFilter),)
    ordering = ("github_username",)
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Commit)
class CommitAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "sha",
        "repository",
        "contributor",
        "committed_at",
        "additions",
        "deletions",
    )
    search_fields = (
        "sha",
        "message",
        "author_name",
        "author_email",
        "repository__name",
        "repository__owner",
        "contributor__github_username",
    )
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        "committed_at",
    )
    ordering = ("-committed_at",)
    date_hierarchy = "committed_at"
    list_select_related = ("repository", "contributor")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        elif db_field.name == "contributor":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Contributor.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Issue)
class IssueAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "number",
        "title",
        "state",
        "author_login",
        "comments_count",
        "github_created_at",
        "github_closed_at",
    )
    search_fields = (
        "title",
        "body",
        "author_login",
        "repository__name",
        "repository__owner",
    )
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        "state",
        "github_created_at",
        "github_closed_at",
    )
    ordering = ("repository", "number")
    date_hierarchy = "github_created_at"
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(IssueComment)
class IssueCommentAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "issue__repository__project__subject__professors"
    list_display = (
        "issue",
        "repository",
        "author_login",
        "github_created_at",
        "body_excerpt",
    )
    search_fields = (
        "body",
        "author_login",
        "issue__title",
        "issue__repository__name",
    )
    list_filter = (
        ("issue__repository", admin.RelatedOnlyFieldListFilter),
        "github_created_at",
    )
    ordering = ("-github_created_at",)
    date_hierarchy = "github_created_at"
    list_select_related = ("issue", "issue__repository")

    @admin.display(description="Repository", ordering="issue__repository")
    def repository(self, obj):
        return obj.issue.repository

    @admin.display(description="Body")
    def body_excerpt(self, obj):
        if not obj.body:
            return ""
        return obj.body[:80]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "issue":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Issue.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PullRequest)
class PullRequestAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "number",
        "title",
        "state",
        "draft",
        "merged",
        "author_login",
        "additions",
        "deletions",
        "changed_files",
        "github_created_at",
        "github_merged_at",
    )
    search_fields = (
        "title",
        "body",
        "author_login",
        "repository__name",
        "repository__owner",
    )
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        "state",
        "draft",
        "merged",
        "github_created_at",
        "github_merged_at",
    )
    ordering = ("repository", "number")
    date_hierarchy = "github_created_at"
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PullRequestComment)
class PullRequestCommentAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "pull_request__repository__project__subject__professors"
    list_display = (
        "pull_request",
        "author_login",
        "github_created_at",
        "body_excerpt",
    )
    search_fields = (
        "body",
        "author_login",
        "pull_request__title",
        "pull_request__repository__name",
    )
    list_filter = (
        ("pull_request__repository", admin.RelatedOnlyFieldListFilter),
        "github_created_at",
    )
    ordering = ("-github_created_at",)
    date_hierarchy = "github_created_at"
    list_select_related = ("pull_request", "pull_request__repository")

    @admin.display(description="Body")
    def body_excerpt(self, obj):
        return (obj.body or "")[:80]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "pull_request":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                PullRequest.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PullRequestReview)
class PullRequestReviewAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "pull_request__repository__project__subject__professors"
    list_display = (
        "pull_request",
        "author_login",
        "state",
        "submitted_at",
    )
    search_fields = (
        "body",
        "author_login",
        "pull_request__title",
        "pull_request__repository__name",
    )
    list_filter = (
        ("pull_request__repository", admin.RelatedOnlyFieldListFilter),
        "state",
        "submitted_at",
    )
    ordering = ("-submitted_at",)
    date_hierarchy = "submitted_at"
    list_select_related = ("pull_request", "pull_request__repository")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "pull_request":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                PullRequest.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PullRequestReviewComment)
class PullRequestReviewCommentAdmin(
    ProfessorScopedAdminMixin, admin.ModelAdmin
):
    professor_lookup = "pull_request__repository__project__subject__professors"
    list_display = (
        "pull_request",
        "review",
        "author_login",
        "path",
        "line",
        "github_created_at",
    )
    search_fields = (
        "body",
        "author_login",
        "path",
        "pull_request__title",
        "pull_request__repository__name",
    )
    list_filter = (
        ("pull_request__repository", admin.RelatedOnlyFieldListFilter),
        "side",
        "github_created_at",
    )
    ordering = ("-github_created_at",)
    date_hierarchy = "github_created_at"
    list_select_related = (
        "pull_request",
        "pull_request__repository",
        "review",
    )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "pull_request":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                PullRequest.objects.all(),
                "repository__project__subject__professors",
            )
        elif db_field.name == "review":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                PullRequestReview.objects.all(),
                "pull_request__repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Branch)
class BranchAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "name",
        "is_default",
        "protected",
        "head_sha",
        "last_synced_at",
    )
    search_fields = (
        "name",
        "head_sha",
        "repository__name",
        "repository__owner",
    )
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        "protected",
        "is_default",
    )
    ordering = ("repository", "name")
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Workflow)
class WorkflowAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "name",
        "path",
        "state",
        "github_updated_at",
    )
    search_fields = ("name", "path", "repository__name")
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        "state",
    )
    ordering = ("repository", "name")
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(WorkflowRun)
class WorkflowRunAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
    list_display = (
        "repository",
        "workflow",
        "run_number",
        "run_attempt",
        "event",
        "head_branch",
        "actor_login",
        "status",
        "conclusion",
        "run_started_at",
    )
    search_fields = (
        "head_sha",
        "head_branch",
        "actor_login",
        "workflow__name",
        "display_title",
    )
    list_filter = (
        ("repository", admin.RelatedOnlyFieldListFilter),
        ("workflow", admin.RelatedOnlyFieldListFilter),
        "event",
        "status",
        "conclusion",
    )
    ordering = ("-run_started_at", "-github_id")
    list_select_related = ("repository", "workflow")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        elif db_field.name == "workflow":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Workflow.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(WorkflowJob)
class WorkflowJobAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = (
        "workflow_run__repository__project__subject__professors"
    )
    list_display = (
        "workflow_run",
        "name",
        "status",
        "conclusion",
        "runner_name",
        "started_at",
        "completed_at",
    )
    search_fields = (
        "name",
        "runner_name",
        "workflow_run__display_title",
        "workflow_run__repository__name",
    )
    list_filter = (
        ("workflow_run", admin.RelatedOnlyFieldListFilter),
        "status",
        "conclusion",
    )
    ordering = ("-started_at", "-github_id")
    list_select_related = ("workflow_run", "workflow_run__repository")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "workflow_run":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                WorkflowRun.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(WorkflowStep)
class WorkflowStepAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = (
        "workflow_job__workflow_run__repository__project__subject__professors"
    )
    list_display = (
        "workflow_job",
        "number",
        "name",
        "status",
        "conclusion",
        "started_at",
        "completed_at",
    )
    search_fields = (
        "name",
        "workflow_job__name",
        "workflow_job__workflow_run__repository__name",
    )
    list_filter = (
        ("workflow_job", admin.RelatedOnlyFieldListFilter),
        "status",
        "conclusion",
    )
    ordering = ("workflow_job", "number")
    list_select_related = (
        "workflow_job",
        "workflow_job__workflow_run",
    )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "workflow_job":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                WorkflowJob.objects.all(),
                "workflow_run__repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(WorkflowArtifact)
class WorkflowArtifactAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = (
        "workflow_run__repository__project__subject__professors"
    )
    list_display = (
        "workflow_run",
        "name",
        "size_in_bytes",
        "expired",
        "github_created_at",
        "expires_at",
    )
    search_fields = (
        "name",
        "digest",
        "workflow_run__display_title",
        "workflow_run__repository__name",
    )
    list_filter = (
        ("workflow_run", admin.RelatedOnlyFieldListFilter),
        "expired",
    )
    ordering = ("-github_created_at", "-github_id")
    list_select_related = ("workflow_run", "workflow_run__repository")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "workflow_run":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                WorkflowRun.objects.all(),
                "repository__project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(GitHubRepositoryStatistics)
class GitHubRepositoryStatisticsAdmin(
    ProfessorScopedAdminMixin,
    admin.ModelAdmin,
):
    professor_lookup = "repository__project__subject__professors"
    list_display = ("repository", "last_synced_at", "updated_at")
    search_fields = ("repository__name", "repository__owner")
    list_filter = (("repository", admin.RelatedOnlyFieldListFilter),)
    ordering = ("repository",)
    list_select_related = ("repository",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
