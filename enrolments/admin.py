from django.contrib import admin

from .models import Enrolment


@admin.register(Enrolment)
class EnrolmentAdmin(admin.ModelAdmin):
    list_display = ["student", "module", "enrolled_on"]
    list_filter = ["module__course"]
    search_fields = ["student__username", "student__last_name", "module__code"]
