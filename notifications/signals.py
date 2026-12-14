from django.db.models.signals import post_save
from django.dispatch import receiver

from attendance.models import AttendanceRecord

from .absence_emails import check_absence_emails


@receiver(post_save, sender=AttendanceRecord, dispatch_uid="scrum85_absence_emails")
def simulate_absence_emails(sender, instance, **kwargs):
    """SCRUM-85: check the absence email rules whenever a mark is saved or corrected."""
    if not instance.session.cancelled:
        check_absence_emails(instance.student, instance.session.module)
