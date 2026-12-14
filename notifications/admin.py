from django.contrib import admin

from .models import Notification, SimulatedEmail


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "message", "created_at", "read"]
    list_filter = ["read"]
    search_fields = ["user__username", "message"]


@admin.register(SimulatedEmail)
class SimulatedEmailAdmin(admin.ModelAdmin):
    list_display = ["student", "module", "kind", "run_start", "created_at"]
    list_filter = ["kind"]
    search_fields = ["student__username", "student__last_name", "module__code"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
