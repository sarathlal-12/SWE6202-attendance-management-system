"""Attendance reports per module, date range, class or student (SCRUM-25).

Teammates: Excel/PDF exports (SCRUM-20) and charts (SCRUM-22) can reuse
`report_sessions(user)` for the area check and `report_rows(records)` for the numbers.
"""
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render
from django.views.decorators.http import require_safe

from academics.models import ClassSession, Module
from attendance.models import AttendanceRecord

from .forms import ReportForm

# A student below this is highlighted so problems are spotted early.
WARNING_PERCENT = 80


def report_sessions(user):
    """The classes this user may report on. Raises 403 for students and anyone without an area."""
    sessions = ClassSession.objects.all()
    if user.is_admin_role:
        return sessions
    if user.is_lecturer:
        return sessions.filter(lecturer=user)
    if user.is_course_manager and user.course_id:
        return sessions.filter(module__course_id=user.course_id)
    if user.is_coordinator and user.division_id:
        return sessions.filter(module__course__division_id=user.division_id)
    raise PermissionDenied


def export_modules(user, sessions):
    modules = Module.objects.all()
    if user.is_admin_role:
        return modules
    if user.is_course_manager:
        return modules.filter(course_id=user.course_id)
    if user.is_coordinator:
        return modules.filter(course__division_id=user.division_id)
    return modules.filter(
        Q(pk__in=sessions.values("module_id")) | Q(assigned_lecturer=user)
    )


def report_rows(records):
    """One row per student per module: classes marked, present, late, absent and attendance %.

    Late counts as attended, the same as on the attendance sheet. Lowest % first.
    """
    status = AttendanceRecord.Status
    counts = records.order_by().values(
        "student_id", "student__first_name", "student__last_name", "student__username",
        "student__student_id", "session__module__code",
    ).annotate(
        total=Count("pk"),
        present=Count("pk", filter=Q(status=status.PRESENT)),
        late=Count("pk", filter=Q(status=status.LATE)),
        absent=Count("pk", filter=Q(status=status.ABSENT)),
    )
    rows = []
    for c in counts:
        name = f"{c['student__first_name']} {c['student__last_name']}".strip()
        percent = 100 * (c["present"] + c["late"]) / c["total"]
        rows.append({
            "student": name or c["student__username"],
            "student_id": c["student__student_id"] or "",
            "module": c["session__module__code"],
            "total": c["total"], "present": c["present"], "late": c["late"], "absent": c["absent"],
            "percent": percent,
            "warning": percent < WARNING_PERCENT,
        })
    rows.sort(key=lambda r: (r["percent"], r["module"], r["student"]))
    return rows


@require_safe
def attendance_report(request):
    sessions = report_sessions(request.user)
    modules = Module.objects.filter(class_sessions__in=sessions).distinct()
    form = ReportForm(request.GET or None, sessions=sessions, modules=modules)
    context = {
        "form": form,
        "warning_percent": WARNING_PERCENT,
        "export_modules": export_modules(request.user, sessions).select_related("course"),
    }
    if form.is_bound and not form.is_valid():
        return render(request, "reports/attendance.html", context)

    records = AttendanceRecord.objects.filter(session__in=sessions)
    choices = form.cleaned_data if form.is_bound else {}
    if choices.get("module"):
        records = records.filter(session__module=choices["module"])
    if choices.get("date_from"):
        records = records.filter(session__date__gte=choices["date_from"])
    if choices.get("date_to"):
        records = records.filter(session__date__lte=choices["date_to"])
    if choices.get("session"):
        records = records.filter(session=choices["session"])
    if choices.get("student"):
        records = records.filter(student=choices["student"])

    rows = report_rows(records)
    total = sum(r["total"] for r in rows)
    context.update({
        "rows": rows,
        "summary": {
            "classes": records.values("session").distinct().count(),
            "percent": 100 * sum(r["present"] + r["late"] for r in rows) / total if total else None,
            "absent": sum(r["absent"] for r in rows),
            "late": sum(r["late"] for r in rows),
            "warnings": sum(r["warning"] for r in rows),
        },
    })
    return render(request, "reports/attendance.html", context)
