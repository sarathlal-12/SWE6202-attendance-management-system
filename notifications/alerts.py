"""Automatic low-attendance and consecutive-absence alerts (SCRUM-21)."""
from django.db.models import Q

from accounts.models import User
from attendance.models import AttendanceRecord
from core.models import get_system_settings

from .models import Notification

CONSECUTIVE_ABSENCE_LIMIT = 3


def _notify_if_no_unread(user, prefix, message):
    """Create a notification unless the user already has an unread one with the same prefix."""
    already_exists = Notification.objects.filter(
        user=user,
        read=False,
        message__startswith=prefix,
    ).exists()
    if not already_exists:
        Notification.objects.create(user=user, message=message[:255])


def _module_staff_recipients(module, session=None):
    """Return active lecturers for this module and active course managers for its course."""
    recipients = {}

    if module.assigned_lecturer and module.assigned_lecturer.is_active:
        recipients[module.assigned_lecturer.pk] = module.assigned_lecturer

    if session and session.lecturer and session.lecturer.is_active:
        recipients[session.lecturer.pk] = session.lecturer

    # Also include any lecturer teaching non-cancelled sessions of this module.
    session_lecturers = User.objects.filter(
        role=User.Role.STAFF,
        staff_level=User.StaffLevel.LECTURER,
        is_active=True,
        class_sessions__module=module,
        class_sessions__cancelled=False,
    ).distinct()
    for lec in session_lecturers:
        recipients[lec.pk] = lec

    course_managers = User.objects.filter(
        role=User.Role.STAFF,
        staff_level=User.StaffLevel.COURSE_MANAGER,
        course=module.course,
        is_active=True,
    )
    for cm in course_managers:
        recipients[cm.pk] = cm

    return list(recipients.values())


def check_attendance_alerts(student, module, session=None):
    """Check both SCRUM-21 rules for one student in one module."""
    rules = get_system_settings()  # SCRUM-27: limit and semester set by an administrator
    records = rules.in_semester(AttendanceRecord.objects.filter(
        student=student,
        session__module=module,
        session__cancelled=False,
    ))
    total = records.count()
    if total == 0:
        return

    # Rule 1: Student attendance drops below the low-attendance limit (75% by default).
    attended = records.filter(status__in=AttendanceRecord.ATTENDED).count()
    percent = round(100 * attended / total, 1)
    limit = rules.low_attendance_percent
    if percent < limit:
        prefix = f"Low attendance in {module.code}:"
        msg = f"{prefix} your attendance is {percent}% (below {limit}%)."
        _notify_if_no_unread(student, prefix, msg)

    # Rule 2: Lecturer & Course Manager alerted when student misses 3+ classes in a row.
    recent_statuses = list(
        records.order_by("-session__date", "-session__start_time")
        .values_list("status", flat=True)
    )
    absent_streak = 0
    for status in recent_statuses:
        if status == AttendanceRecord.Status.ABSENT:
            absent_streak += 1
        else:
            break

    if absent_streak >= CONSECUTIVE_ABSENCE_LIMIT:
        student_name = student.get_full_name() or student.username
        prefix = f"Consecutive absences in {module.code} ({student_name}):"
        msg = f"{prefix} missed {absent_streak} classes in a row."
        for staff_user in _module_staff_recipients(module, session=session):
            _notify_if_no_unread(staff_user, prefix, msg)