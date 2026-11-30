"""Read-only registration records for trusted administrators.

Ticket status and capacity changes must go through application services,
not direct Django admin edits.
"""
from django.contrib import admin

from .models import Registration


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'event', 'status', 'email', 'registered_at')
    list_filter = ('status', 'event')
    search_fields = ('full_name', 'email', 'ticket_code', 'event__title')
    list_select_related = ('event',)
    ordering = ('-registered_at',)
    readonly_fields = (
        'event', 'owner', 'full_name', 'email', 'mobile', 'ticket_code',
        'status', 'registered_at', 'checked_in_at', 'checked_in_by',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .models import CheckInUndo

@admin.register(CheckInUndo)
class CheckInUndoAdmin(admin.ModelAdmin):
    list_display = ("registration", "undone_by", "undone_at", "previous_checked_in_at", "previous_checked_in_by")
    list_select_related = ("registration", "undone_by", "previous_checked_in_by")
    readonly_fields = ("registration", "undone_by", "undone_at", "previous_checked_in_at", "previous_checked_in_by")
    ordering = ("-undone_at",)
    def has_view_permission(self, request, obj=None):
        return request.user.is_authenticated and request.user.is_active and request.user.is_superuser
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
