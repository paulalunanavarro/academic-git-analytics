from django.contrib import admin

from .models import Commit, Contributor, Repository


@admin.register(Repository)
class RepositoryAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "project", "github_id", "last_sync")
    search_fields = (
        "name",
        "owner",
        "github_url",
        "github_id",
        "project__title",
    )
    list_filter = ("project", "last_sync")
    ordering = ("owner", "name")
    list_select_related = ("project",)


@admin.register(Contributor)
class ContributorAdmin(admin.ModelAdmin):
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
    list_filter = ("repository",)
    ordering = ("github_username",)
    list_select_related = ("repository",)


@admin.register(Commit)
class CommitAdmin(admin.ModelAdmin):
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
    list_filter = ("repository", "committed_at")
    ordering = ("-committed_at",)
    date_hierarchy = "committed_at"
    list_select_related = ("repository", "contributor")
