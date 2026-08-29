from django.contrib import admin

from apps.users.admin_mixins import ProfessorScopedAdminMixin
from apps.users.models import User

from .models import Subject


@admin.register(Subject)
class SubjectAdmin(ProfessorScopedAdminMixin, admin.ModelAdmin):
    professor_lookup = "professors"
    list_display = (
        "code",
        "name",
        "academic_year",
        "professor_usernames",
        "is_active",
    )
    search_fields = (
        "code",
        "name",
        "description",
        "professors__username",
        "professors__email",
    )
    list_filter = (
        "is_active",
        "academic_year",
        ("professors", admin.RelatedOnlyFieldListFilter),
    )
    ordering = ("-academic_year", "code")

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("professors")

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "professors":
            kwargs["queryset"] = User.objects.filter(
                role=User.Role.PROFESSOR
            ).order_by("username")
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if not request.user.is_superuser:
            form.instance.professors.add(request.user)

    @admin.display(description="Professors")
    def professor_usernames(self, obj):
        return ", ".join(
            professor.username for professor in obj.professors.all()
        )
