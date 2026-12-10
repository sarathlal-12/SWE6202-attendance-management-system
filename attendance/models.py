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

    def correct(self, *, status, remark, reason, user):
        """Change a saved mark and keep a history entry (SCRUM-17).

        Returns the new AttendanceChange, or None if nothing changed.
        Call it inside transaction.atomic() so the mark and its history are saved together.
        """
        if (status, remark) == (self.status, self.remark):
            return None
        change = AttendanceChange.objects.create(
            record=self, changed_by=user, reason=reason,
            old_status=self.status, new_status=status, old_remark=self.remark, new_remark=remark,
        )
        self.status, self.remark = status, remark
        self.save(update_fields=["status", "remark"])
        return change


class AttendanceChange(models.Model):
    """One correction to a saved mark: who changed what, when and why (SCRUM-17).

    History is never edited or deleted, so a record with history cannot be deleted either.
    """

    record = models.ForeignKey(AttendanceRecord, on_delete=models.PROTECT, related_name="changes")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_changes",
    )
    changed_at = models.DateTimeField(auto_now_add=True)
    old_status = models.CharField(max_length=7, choices=AttendanceRecord.Status.choices)
    new_status = models.CharField(max_length=7, choices=AttendanceRecord.Status.choices)
    old_remark = models.CharField(max_length=200, blank=True)
    new_remark = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=200)

    class Meta:
        ordering = ["-changed_at", "-pk"]

    def __str__(self):
        return (f"{self.record.student}: {self.get_old_status_display()} → "
                f"{self.get_new_status_display()} by {self.changed_by}")


class CheckIn(models.Model):
    """A student's "I'm Present" request during a running class (SCRUM-82).

    Approving it marks the student Present; declining leaves them unmarked.
    One request per student per class, so a declined student cannot keep asking.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting for the lecturer"
        APPROVED = "APPROVED", "Approved"
        DECLINED = "DECLINED", "Declined"

    session = models.ForeignKey(ClassSession, on_delete=models.PROTECT, related_name="check_ins")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="check_ins")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
    )

    class Meta:
        ordering = ["requested_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="one_check_in_per_class")
        ]

    def __str__(self):
        return f"{self.student}: {self.get_status_display()} ({self.session})"
