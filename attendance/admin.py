from django.contrib import admin

from .models import AttendanceRecord


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ["session", "student", "status", "remark"]
    list_filter = ["status", "session__module"]
    search_fields = ["student__username", "student__last_name", "student__student_id"]
