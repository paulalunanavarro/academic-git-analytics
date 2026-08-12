from django.contrib import admin

from .models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "academic_year", "status")
    search_fields = ("title", "description", "subject__code", "subject__name")
    list_filter = ("status", "academic_year", "subject")
    ordering = ("-created_at",)
    list_select_related = ("subject",)
