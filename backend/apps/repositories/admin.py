from django.contrib import admin

from apps.projects.models import Project
from apps.users.admin_mixins import ProfessorScopedAdminMixin

from .models import Commit, Contributor, Issue, IssueComment, Repository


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
