from django.conf import settings
from django.db import models

from academics.models import ClassSession


class AttendanceRecord(models.Model):
    """One student's mark for one class (SCRUM-16)."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"

    # Late counts as attended in every percentage.
    ATTENDED = [Status.PRESENT, Status.LATE]

    # PROTECT: a class or student with attendance cannot be deleted by mistake.
    session = models.ForeignKey(ClassSession, on_delete=models.PROTECT, related_name="attendance")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance",
    )
    status = models.CharField(max_length=7, choices=Status.choices)
    remark = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["session", "student"]
        constraints = [
            # The same student can never be marked twice for the same class.
            models.UniqueConstraint(fields=["session", "student"], name="unique_session_student")
        ]

    def __str__(self):
        return f"{self.student}: {self.get_status_display()} ({self.session})"
