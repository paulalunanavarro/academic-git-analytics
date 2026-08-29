from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "role",
        "is_staff",
        "is_superuser",
        "is_active",
    )
    search_fields = ("username", "email", "first_name", "last_name")
    list_filter = ("role", "is_staff", "is_superuser", "is_active", "groups")
    ordering = ("username",)
    fieldsets = UserAdmin.fieldsets + (
        ("Platform role", {"fields": ("role",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Platform role", {"fields": ("role",)}),
    )
