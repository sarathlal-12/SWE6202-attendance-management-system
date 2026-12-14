from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

DEFAULT_LOW_ATTENDANCE_PERCENT = 75


class SystemSettings(models.Model):
    """University rules an administrator can change without a code change (SCRUM-27).

    There is only ever one row. Always read it with `get_system_settings()`, which is
    called on every request, so a change takes effect straight away.
    """

    low_attendance_percent = models.PositiveSmallIntegerField(
        "low-attendance limit (%)",
        default=DEFAULT_LOW_ATTENDANCE_PERCENT,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Students below this are flagged in alerts, reports, charts and My Attendance.",
    )
    semester_start = models.DateField(null=True, blank=True)
    semester_end = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
    )

    class Meta:
        verbose_name = verbose_name_plural = "system settings"

    def __str__(self):
        return "System settings"

    def clean(self):
        if bool(self.semester_start) != bool(self.semester_end):
            raise ValidationError("Set both semester dates, or leave both empty.")
        if self.semester_start and self.semester_start > self.semester_end:
            raise ValidationError("The semester must start on or before the day it ends.")

    def save(self, *args, **kwargs):
        self.pk = 1  # only one row
        super().save(*args, **kwargs)

    @property
    def has_semester(self):
        return bool(self.semester_start and self.semester_end)

    def in_semester(self, queryset, date_field="session__date"):
        """Limit a queryset to the current semester. With no semester set, nothing changes."""
        if not self.has_semester:
            return queryset
        return queryset.filter(**{
            f"{date_field}__gte": self.semester_start,
            f"{date_field}__lte": self.semester_end,
        })


def get_system_settings():
    """The one settings row, created with the defaults the first time it is needed."""
    return SystemSettings.objects.get_or_create(pk=1)[0]
