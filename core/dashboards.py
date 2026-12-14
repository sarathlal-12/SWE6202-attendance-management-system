"""Numbers for each role's home page dashboard (SCRUM-103).

Everything here reuses the rules other stories already built: the area each person may
see (`report_sessions`, SCRUM-24/25), the low-attendance limit and semester (SCRUM-27),
and "Late counts as attended". Nothing new is decided here.
"""
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.utils import timezone

from academics.models import ClassSession, Module
from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

from .models import get_system_settings


def _percent(attended, total):
    return round(100 * attended / total, 1) if total else None


def _shown(percent, limit):
    """Text and tile colour for a percentage: red below the limit, green otherwise."""
    if percent is None:
        return {"text": "–", "tone": "", "note": "No marks yet"}
    if percent < limit:
        return {"text": f"{percent:.0f}%", "tone": "warning", "note": f"Below the {limit}% limit"}
    return {"text": f"{percent:.0f}%", "tone": "good", "note": f"At or above {limit}%"}


def _area_summary(sessions, rules, limit_rows=5):
    """Overall attendance %, records, and the students below the limit, for a set of classes."""
    from reports.views import report_rows  # avoid a circular import at load time

    records = rules.in_semester(AttendanceRecord.objects.filter(session__in=sessions))
    counts = records.aggregate(
        total=Count("pk"), attended=Count("pk", filter=Q(status__in=AttendanceRecord.ATTENDED)))
    rows = report_rows(records, rules.low_attendance_percent)
    at_risk = [row for row in rows if row["warning"]]
    percent = _percent(counts["attended"], counts["total"])
    return {
        "percent": percent,
        "shown": _shown(percent, rules.low_attendance_percent),
        "records": counts["total"],
        "at_risk_count": len(at_risk),
        "at_risk": at_risk[:limit_rows],
    }


def _week_bounds(today):
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def admin_dashboard(user):
    from reports.views import report_sessions

    rules = get_system_settings()
    today = timezone.localdate()
    week_start, week_end = _week_bounds(today)
    sessions = report_sessions(user)
    return {
        "rules": rules,
        "summary": _area_summary(sessions, rules),
        "students": User.objects.filter(role=User.Role.STUDENT, is_active=True).count(),
        "staff": User.objects.filter(role=User.Role.STAFF, is_active=True).count(),
        "modules": Module.objects.count(),
        "classes_this_week": sessions.filter(date__range=(week_start, week_end)).count(),
        "today": sessions.filter(date=today).select_related("module", "room", "lecturer")[:8],
    }


def staff_dashboard(user):
    """Lecturers, course managers and coordinators. `has_area` is False when nothing is assigned yet."""
    from reports.views import report_sessions

    rules = get_system_settings()
    today = timezone.localdate()
    week_start, week_end = _week_bounds(today)
    try:
        sessions = report_sessions(user)
    except PermissionDenied:
        return {"has_area": False, "rules": rules}

    data = {
        "has_area": True,
        "rules": rules,
        "summary": _area_summary(sessions, rules),
        "classes_this_week": sessions.filter(date__range=(week_start, week_end)).count(),
        "today": sessions.filter(date=today).select_related("module", "room")[:8],
    }
    if user.is_lecturer:
        modules = Module.objects.filter(Q(assigned_lecturer=user) | Q(class_sessions__in=sessions)).distinct()
        data["modules"] = modules.count()
        # Classes already over but not marked yet.
        now = timezone.localtime()
        past = sessions.filter(Q(date__lt=today) | Q(date=today, end_time__lte=now.time()))
        data["unmarked"] = past.annotate(marks=Count("attendance")).filter(marks=0).count()
    else:
        modules = Module.objects.filter(class_sessions__in=sessions).distinct()
        data["modules"] = modules.count()
        data["students"] = Enrolment.objects.filter(module__in=modules).values("student").distinct().count()
    return data


def student_dashboard(user):
    rules = get_system_settings()
    today = timezone.localdate()
    cards = []
    attended_all = total_all = 0
    for enrolment in Enrolment.objects.filter(student=user).select_related("module").order_by("module__code"):
        records = rules.in_semester(AttendanceRecord.objects.filter(
            student=user, session__module=enrolment.module, session__cancelled=False))
        total = records.count()
        attended = records.filter(status__in=AttendanceRecord.ATTENDED).count()
        attended_all += attended
        total_all += total
        cards.append({"module": enrolment.module, "percent": _percent(attended, total), "total": total})
    upcoming = ClassSession.objects.filter(
        module__enrolments__student=user, module__course_id=user.course_id,
        date__gte=today, cancelled=False,
    ).select_related("module", "room").order_by("date", "start_time").distinct()[:3]
    percent = _percent(attended_all, total_all)
    for card in cards:
        card["shown"] = _shown(card["percent"], rules.low_attendance_percent)
    return {
        "rules": rules,
        "percent": percent,
        "shown": {**_shown(percent, rules.low_attendance_percent),
                  "limit_note": f"The limit is {rules.low_attendance_percent}%"},
        "classes": total_all,
        "absences": rules.in_semester(AttendanceRecord.objects.filter(
            student=user, session__cancelled=False, status=AttendanceRecord.Status.ABSENT)).count(),
        "cards": cards,
        "below": sum(1 for c in cards if c["percent"] is not None and c["percent"] < rules.low_attendance_percent),
        "upcoming": upcoming,
    }
