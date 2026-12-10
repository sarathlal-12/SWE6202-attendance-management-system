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
