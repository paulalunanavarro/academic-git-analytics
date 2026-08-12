from django.contrib import admin

from .models import Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "academic_year", "is_active")
    search_fields = ("code", "name", "description")
    list_filter = ("is_active", "academic_year")
    ordering = ("-academic_year", "code")
