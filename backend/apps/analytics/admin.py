from django.contrib import admin

from .models import RepositoryMetrics


@admin.register(RepositoryMetrics)
class RepositoryMetricsAdmin(admin.ModelAdmin):
    list_display = (
        "repository",
        "total_commits",
        "total_contributors",
        "total_additions",
        "total_deletions",
        "activity_days",
    )
    search_fields = (
        "repository__name",
        "repository__owner",
        "repository__project__title",
    )
    ordering = ("repository__owner", "repository__name")
    list_select_related = ("repository", "repository__project")
