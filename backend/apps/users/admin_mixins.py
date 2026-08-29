class ProfessorScopedAdminMixin:
    professor_lookup = None

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        if not self._is_academic_manager(request.user):
            return queryset.none()
        return queryset.filter(
            **{self.professor_lookup: request.user}
        ).distinct()

    def has_module_permission(self, request):
        return self._is_academic_manager(
            request.user
        ) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        allowed = super().has_view_permission(request, obj)
        return self._has_scoped_object_permission(request, obj, allowed)

    def has_change_permission(self, request, obj=None):
        allowed = super().has_change_permission(request, obj)
        return self._has_scoped_object_permission(request, obj, allowed)

    def has_delete_permission(self, request, obj=None):
        allowed = super().has_delete_permission(request, obj)
        return self._has_scoped_object_permission(request, obj, allowed)

    def has_add_permission(self, request):
        return self._is_academic_manager(
            request.user
        ) and super().has_add_permission(request)

    def scope_related_queryset(self, request, queryset, professor_lookup):
        if request.user.is_superuser:
            return queryset
        if not self._is_academic_manager(request.user):
            return queryset.none()
        return queryset.filter(
            **{professor_lookup: request.user}
        ).distinct()

    def _has_scoped_object_permission(self, request, obj, allowed):
        if not allowed or not self._is_academic_manager(request.user):
            return False
        if obj is None or request.user.is_superuser:
            return True
        return self.get_queryset(request).filter(pk=obj.pk).exists()

    def _is_academic_manager(self, user):
        return bool(
            user.is_active
            and user.is_staff
            and (user.is_superuser or getattr(user, "is_professor", False))
        )
