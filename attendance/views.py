"""The lecturer's attendance sheet (SCRUM-16)."""
from datetime import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods

from academics.staff_views import class_enrolments, lecturer_classes

from .forms import SheetForm
from .models import AttendanceRecord


def module_percentages(module, students):
    """{student id: attendance % for the module}. Students with no marks yet are left out."""
    counts = AttendanceRecord.objects.filter(
        session__module=module, student__in=students,
    ).order_by().values("student_id").annotate(
        total=Count("pk"), attended=Count("pk", filter=Q(status__in=AttendanceRecord.ATTENDED)),
    )
    return {c["student_id"]: 100 * c["attended"] / c["total"] for c in counts}


def has_started(session):
    start = timezone.make_aware(datetime.combine(session.date, session.start_time))
    return start <= timezone.now()


@require_http_methods(["GET", "HEAD", "POST"])
def sheet(request, pk=None):
    """Without a class: the first class on the chosen date (today if none is chosen)."""
    if not request.user.is_lecturer:
        raise PermissionDenied
    own_classes = lecturer_classes(request.user)
    if pk:
        # Only the lecturer's own classes, so someone else's class is "not found".
        session = get_object_or_404(own_classes, pk=pk)
        day = session.date
    else:
        try:
            day = parse_date(request.GET.get("date", ""))
        except ValueError:  # e.g. 30 February
            day = None
        day = day or timezone.localdate()
        session = None
    classes = list(own_classes.filter(date=day))
    if session is None and classes:
        session = classes[0]
    context = {"day": day, "classes": classes, "session": session}
    if session is None:
        return render(request, "attendance/sheet.html", context)

    students = [e.student for e in class_enrolments(session)]
    records = {r.student_id: r for r in session.attendance.filter(student__in=students)}
    can_mark = has_started(session)
    posted = request.method == "POST" and pk is not None
    if posted and not can_mark:
        messages.error(request, "This class has not started yet, so it cannot be marked.")
        return redirect("attendance:sheet", pk=session.pk)

    form = SheetForm(request.POST if posted else None, students=students, records=records)
    if posted and students and form.is_valid():
        with transaction.atomic():
            for student in students:
                # Saving again changes the same record; it never adds a second one.
                AttendanceRecord.objects.update_or_create(
                    session=session, student=student,
                    defaults={
                        "status": form.cleaned_data[f"status_{student.pk}"],
                        "remark": form.cleaned_data[f"remark_{student.pk}"],
                    },
                )
        messages.success(request, "Attendance saved.")
        return redirect("attendance:sheet", pk=session.pk)

    percentages = module_percentages(session.module, students)
    context.update({
        "form": form,
        "can_mark": can_mark,
        "already_marked": bool(records),
        "rows": [
            {
                "student": s,
                "status": form.status_field(s),
                "remark": form.remark_field(s),
                "percentage": percentages.get(s.pk),
            }
            for s in students
        ],
        "average": sum(percentages.values()) / len(percentages) if percentages else None,
    })
    return render(request, "attendance/sheet.html", context)
