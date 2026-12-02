from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Django's standard user admin, plus the role and staff level."""

    list_display = ('username', 'first_name', 'last_name', 'email', 'role', 'staff_level', 'is_active')
    list_filter = ('role', 'staff_level', 'is_active')
    fieldsets = UserAdmin.fieldsets + (('Role', {'fields': ('role', 'staff_level', 'division', 'course', 'year', 'student_id')}),)
    add_fieldsets = UserAdmin.add_fieldsets + (('Role', {'fields': ('role', 'staff_level', 'division', 'course', 'year', 'student_id')}),)
