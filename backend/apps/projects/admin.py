from django.contrib import admin

from apps.subjects.models import Subject
from apps.users.admin_mixins import ProfessorScopedAdminMixin

from .models import Project


@admin.register(Project)
class ProjectAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "subject__professors"
    list_display = (
        "title",
        "subject",
        "work_type",
        "collaboration_mode",
        "expected_contributors",
        "status",
    )
    search_fields = ("title", "description", "subject__code", "subject__name")
    list_filter = (
        "work_type",
        "collaboration_mode",
        "status",
        "academic_year",
        ("subject", admin.RelatedOnlyFieldListFilter),
    )
    ordering = ("-created_at",)
    list_select_related = ("subject",)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "subject":
            kwargs["queryset"] = self.scope_related_queryset(
                request,
                Subject.objects.all(),
                "professors",
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
