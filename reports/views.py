"""Attendance reports per module, date range, class or student (SCRUM-25).

Teammates: Excel/PDF exports (SCRUM-20) and charts (SCRUM-22) can reuse
`report_sessions(user)` for the area check and `report_rows(records)` for the numbers.
"""
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
# from django.shortcuts import render
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from academics.models import ClassSession, Module
from attendance.models import AttendanceRecord
from core.models import get_system_settings

from .forms import ReportForm

def report_sessions(user):
    """The classes this user may report on. Raises 403 for students and anyone without an area."""
    # SCRUM-26: cancelled classes never count against anyone's attendance.
    sessions = ClassSession.objects.filter(cancelled=False)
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


def report_rows(records, warning_percent=None):
    """One row per student per module: classes marked, present, late, absent and attendance %.

    Late counts as attended, the same as on the attendance sheet. Lowest % first.
    A row below the low-attendance limit (SCRUM-27 settings) is marked as a warning.
    """
    if warning_percent is None:
        warning_percent = get_system_settings().low_attendance_percent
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
            "warning": percent < warning_percent,
        })
    rows.sort(key=lambda r: (r["percent"], r["module"], r["student"]))
    return rows


@require_safe
def attendance_report(request):
    sessions = report_sessions(request.user)
    modules = Module.objects.filter(class_sessions__in=sessions).distinct()
    rules = get_system_settings()
    # SCRUM-27: the first visit shows the current semester. Dates the user picks always win.
    initial = {"date_from": rules.semester_start, "date_to": rules.semester_end} if rules.has_semester else {}
    form = ReportForm(request.GET or None, sessions=sessions, modules=modules, initial=initial)
    context = {
        "form": form,
        "warning_percent": rules.low_attendance_percent,
        "export_modules": export_modules(request.user, sessions).select_related("course"),
    }
    if form.is_bound and not form.is_valid():
        return render(request, "reports/attendance.html", context)

    records = AttendanceRecord.objects.filter(session__in=sessions)
    choices = form.cleaned_data if form.is_bound else initial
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

    rows = report_rows(records, rules.low_attendance_percent)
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

# ---- Charts per module (SCRUM-22) --------------------------------------------------

def report_modules(user):
    """Modules inside this user's own area. Raises 403 for students or staff with no area."""
    qs = Module.objects.select_related("course", "course__division").order_by("course__code", "code")
    if user.is_admin_role:
        return qs
    if user.is_lecturer:
        return qs.filter(
            Q(assigned_lecturer=user)
            | Q(class_sessions__lecturer=user, class_sessions__cancelled=False)
        ).distinct()
    if user.is_course_manager and user.course_id:
        return qs.filter(course_id=user.course_id)
    if user.is_coordinator and user.division_id:
        return qs.filter(course__division_id=user.division_id)
    raise PermissionDenied


@require_safe
def charts_dashboard(request):
    """Interactive charts dashboard for the user's area."""
    from django.urls import reverse

    rules = get_system_settings()
    sessions = rules.in_semester(report_sessions(request.user), "date")  # SCRUM-27
    modules = list(report_modules(request.user))
    can_compare = (
        request.user.is_admin_role
        or request.user.is_coordinator
        or request.user.is_course_manager
    )

    status = AttendanceRecord.Status
    counts = (
        AttendanceRecord.objects.filter(session__in=sessions, session__module__in=modules)
        .order_by()
        .values("session__module_id")
        .annotate(
            total=Count("pk"),
            present=Count("pk", filter=Q(status=status.PRESENT)),
            late=Count("pk", filter=Q(status=status.LATE)),
            absent=Count("pk", filter=Q(status=status.ABSENT)),
        )
    )
    stats_by_module = {c["session__module_id"]: c for c in counts}

    module_cards = []
    compare_labels, compare_values, compare_urls = [], [], []
    compare_present, compare_late, compare_absent = [], [], []
    total_present = total_late = total_absent = 0
    low_modules = 0

    for mod in modules:
        c = stats_by_module.get(mod.pk)
        if c and c["total"] > 0:
            attended = c["present"] + c["late"]
            pct = round(100 * attended / c["total"], 1)
            total_present += c["present"]
            total_late += c["late"]
            total_absent += c["absent"]
            if pct < rules.low_attendance_percent:
                low_modules += 1
        else:
            pct = None

        module_cards.append({"module": mod, "percent": pct})
        if can_compare:
            compare_labels.append(f"{mod.code} ({mod.course.code})")
            compare_values.append(pct if pct is not None else 0)
            compare_urls.append(reverse("reports:module-chart", args=[mod.pk]))
            compare_present.append(c["present"] if c else 0)
            compare_late.append(c["late"] if c else 0)
            compare_absent.append(c["absent"] if c else 0)

    total_records = total_present + total_late + total_absent
    overall_percent = round(100 * (total_present + total_late) / total_records, 1) if total_records else None

    return render(
        request,
        "reports/charts.html",
        {
            "module_cards": module_cards,
            "can_compare": can_compare,
            "compare_labels": compare_labels,
            "compare_values": compare_values,
            "compare_urls": compare_urls,
            "compare_present": compare_present,
            "compare_late": compare_late,
            "compare_absent": compare_absent,
            "overall_breakdown": [total_present, total_late, total_absent],
            "low_attendance_percent": rules.low_attendance_percent,
            "settings": rules,
            "summary": {
                "modules_count": len(modules),
                "overall_percent": overall_percent,
                "total_records": total_records,
                "low_modules": low_modules,
            },
        },
    )


@require_safe
def module_semester_chart(request, module_id):
    """Interactive semester trend & breakdown charts for one module."""
    rules = get_system_settings()
    sessions = rules.in_semester(report_sessions(request.user), "date")  # SCRUM-27
    module = get_object_or_404(report_modules(request.user), pk=module_id)

    status = AttendanceRecord.Status
    session_counts = (
        AttendanceRecord.objects.filter(session__in=sessions, session__module=module)
        .order_by("session__date", "session__start_time")
        .values("session_id", "session__date", "session__start_time")
        .annotate(
            total=Count("pk"),
            present=Count("pk", filter=Q(status=status.PRESENT)),
            late=Count("pk", filter=Q(status=status.LATE)),
            absent=Count("pk", filter=Q(status=status.ABSENT)),
        )
    )

    labels, values = [], []
    present_counts, late_counts, absent_counts = [], [], []

    for row in session_counts:
        labels.append(f"{row['session__date']:%d %b %Y} ({row['session__start_time']:%H:%M})")
        attended = row["present"] + row["late"]
        values.append(round(100 * attended / row["total"], 1))
        present_counts.append(row["present"])
        late_counts.append(row["late"])
        absent_counts.append(row["absent"])

    sum_p, sum_l, sum_a = sum(present_counts), sum(late_counts), sum(absent_counts)
    total = sum_p + sum_l + sum_a

    return render(
        request,
        "reports/module_chart.html",
        {
            "module": module,
            "labels": labels,
            "values": values,
            "present_counts": present_counts,
            "late_counts": late_counts,
            "absent_counts": absent_counts,
            "breakdown": [sum_p, sum_l, sum_a],
            "low_attendance_percent": rules.low_attendance_percent,
            "settings": rules,
            "stats": {
                "overall_percent": round(100 * (sum_p + sum_l) / total, 1) if total else None,
                "classes_count": len(labels),
                "best_percent": max(values) if values else None,
                "lowest_percent": min(values) if values else None,
            },
        },
    )