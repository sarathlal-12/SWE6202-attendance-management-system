from django.contrib import admin

from .models import AttendanceChange, AttendanceRecord, CheckIn


class ReadOnlyAdmin(admin.ModelAdmin):
    """Marks are changed on the site, where a reason and history are required (SCRUM-17)."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(ReadOnlyAdmin):
    list_display = ["session", "student", "status", "remark"]
    list_filter = ["status", "session__module"]
    search_fields = ["student__username", "student__last_name", "student__student_id"]


@admin.register(AttendanceChange)
class AttendanceChangeAdmin(ReadOnlyAdmin):
    list_display = ["changed_at", "record", "old_status", "new_status", "reason", "changed_by"]
    list_filter = ["new_status"]
    search_fields = ["record__student__username", "record__student__last_name", "reason"]


@admin.register(CheckIn)
class CheckInAdmin(ReadOnlyAdmin):
    list_display = ["requested_at", "session", "student", "status", "decided_by"]
    list_filter = ["status"]
    search_fields = ["student__username", "student__last_name", "student__student_id"]
