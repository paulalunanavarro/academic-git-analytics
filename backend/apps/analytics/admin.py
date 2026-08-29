from django.contrib import admin

from apps.repositories.models import Repository
from apps.users.admin_mixins import ProfessorScopedAdminMixin

from .models import RepositoryMetrics


@admin.register(RepositoryMetrics)
class RepositoryMetricsAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "repository__project__subject__professors"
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

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "repository":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Repository.objects.all(),
                "project__subject__professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
