from django.conf import settings
from django.db import models


class Notification(models.Model):
    """A short message shown to one user inside the system (SCRUM-26).

    Teammates: absence alerts (SCRUM-21) can reuse this with `Notification.objects.create(...)`.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications",
    )
    message = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["user", "read"])]

    def __str__(self):
        return f"{self.user}: {self.message}"


class SimulatedEmail(models.Model):
    """An absence email the system would have sent (SCRUM-85).

    This is a simulation: nothing is ever sent. Each email is stored here so an
    administrator can read it in the Email outbox. One email of each kind is kept per
    absence run, so saving or correcting marks never creates a duplicate.
    """

    class Kind(models.TextChoices):
        TWO_DAYS = "two_days", "Absent 2 days in a row"
        FOUR_WEEKS = "four_weeks", "Absent for more than 4 weeks"

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="simulated_emails",
    )
    module = models.ForeignKey("academics.Module", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    run_start = models.DateField(help_text="First day of the absence run this email is about.")
    to = models.CharField("to", max_length=254, blank=True)
    subject = models.CharField(max_length=255)
    body = models.TextField(help_text="HTML built from the SCRUM-84 designs.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "module", "kind", "run_start"], name="one_email_per_absence_run",
            ),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} to {self.student} ({self.module.code})"
