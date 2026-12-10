from django.db.models.signals import post_save
from django.dispatch import receiver

from notifications.alerts import check_attendance_alerts

from .models import AttendanceRecord


@receiver(post_save, sender=AttendanceRecord)
def trigger_low_attendance_alerts(sender, instance, **kwargs):
    """Run SCRUM-21 checks whenever an attendance mark is saved or corrected."""
    if not instance.session.cancelled:
        check_attendance_alerts(
            instance.student,
            instance.session.module,
            session=instance.session,
        )