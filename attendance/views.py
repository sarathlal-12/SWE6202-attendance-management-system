"""The lecturer's attendance sheet (SCRUM-16)."""
from datetime import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import pluralize
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_safe
from core.models import get_system_settings
from enrolments.models import Enrolment

from academics.staff_views import class_enrolments, lecturer_classes

from .forms import CorrectionForm, SheetForm
from .models import AttendanceChange, AttendanceRecord, CheckIn


def module_percentages(module, students):
    """{student id: attendance % for the module}. Students with no marks yet are left out."""
    counts = AttendanceRecord.objects.filter(
        session__module=module, session__cancelled=False, student__in=students,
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
    # SCRUM-26: a cancelled class is never marked.
    can_mark = has_started(session) and not session.cancelled
    posted = request.method == "POST" and pk is not None
    if posted and not can_mark:
        messages.error(request, "This class was cancelled, so it cannot be marked." if session.cancelled
                       else "This class has not started yet, so it cannot be marked.")
        return redirect("attendance:sheet", pk=session.pk)

    form = SheetForm(request.POST if posted else None, students=students, records=records)
    if posted and students and form.is_valid():
        corrected = 0
        with transaction.atomic():
            # Lock the saved marks so two saves at once cannot lose a history entry.
            saved = {r.student_id: r for r in session.attendance.select_for_update().filter(student__in=students)}
            for student in students:
                status = form.cleaned_data[f"status_{student.pk}"]
                remark = form.cleaned_data[f"remark_{student.pk}"]
                if student.pk in saved:
                    # SCRUM-17: a saved mark is only changed through a correction with a reason.
                    reason = form.cleaned_data.get("reason", "")
                    if saved[student.pk].correct(status=status, remark=remark, reason=reason, user=request.user):
                        corrected += 1
                else:
                    AttendanceRecord.objects.create(session=session, student=student, status=status, remark=remark)
        messages.success(request, "Attendance saved." if not corrected else
                         f"Attendance saved. {corrected} saved mark{pluralize(corrected)} corrected.")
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
        "changes": AttendanceChange.objects.filter(record__session=session).select_related(
            "record__student", "changed_by"),
        # SCRUM-82: "I'm Present" requests waiting for the lecturer.
        "pending_check_ins": session.check_ins.filter(status=CheckIn.Status.PENDING).select_related("student"),
    })
    return render(request, "attendance/sheet.html", context)


# ---- Corrections (SCRUM-17) ---------------------------------------------------------

def can_correct(user, record):
    """Administrators can correct any mark; a lecturer only marks in their own classes."""
    return user.is_admin_role or (user.is_lecturer and record.session.lecturer_id == user.pk)


@require_http_methods(["GET", "HEAD", "POST"])
def correct(request, pk):
    record = get_object_or_404(
        AttendanceRecord.objects.select_related("session__module", "session__room", "student"), pk=pk)
    if not can_correct(request.user, record):
        raise PermissionDenied
    form = CorrectionForm(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # A fresh, locked copy: the form has already put the new values on its own copy.
            saved = AttendanceRecord.objects.select_for_update().get(pk=record.pk)
            saved.correct(status=form.cleaned_data["status"], remark=form.cleaned_data["remark"],
                          reason=form.cleaned_data["reason"], user=request.user)
        messages.success(request, "Attendance corrected.")
        if request.user.is_admin_role:
            return redirect("attendance:changes")
        return redirect("attendance:sheet", pk=record.session_id)
    record.refresh_from_db(fields=["status", "remark"])  # show the saved mark, not the typed one
    return render(request, "attendance/correct.html", {
        "form": form, "record": record,
        "changes": record.changes.select_related("changed_by"),
    })


def admin_only(request):
    if not request.user.is_admin_role:
        raise PermissionDenied


def search_people(query, prefix):
    """Q for a name, username or student ID under a related field such as "record__student".

    Every word must match one of the fields, so a full name like "Leah Brooks" finds
    first name Leah + last name Brooks (TC31).
    """
    q = Q()
    for word in query.split():
        matches_word = Q()
        for field in ("first_name", "last_name", "username", "student_id"):
            matches_word |= Q(**{f"{prefix}__{field}__icontains": word})
        q &= matches_word
    return q


@require_http_methods(["GET", "HEAD"])
def changes(request):
    """Every correction, newest first. Administrators only."""
    admin_only(request)
    query = request.GET.get("q", "").strip()
    found = AttendanceChange.objects.select_related(
        "record__student", "record__session__module", "changed_by")
    if query:
        found = found.filter(
            search_people(query, "record__student") | search_people(query, "changed_by") |
            Q(record__session__module__code__icontains=query) | Q(reason__icontains=query))
    return render(request, "attendance/changes.html", {
        "q": query, "page": Paginator(found, 50).get_page(request.GET.get("page")),
    })


@require_http_methods(["GET", "HEAD"])
def records(request):
    """Find a saved mark to correct. Administrators only."""
    admin_only(request)
    query = request.GET.get("q", "").strip()
    found = AttendanceRecord.objects.select_related("student", "session__module").order_by(
        "-session__date", "-session__start_time", "student__last_name", "student__first_name")
    if query:
        found = found.filter(search_people(query, "student") | Q(session__module__code__icontains=query))
    return render(request, "attendance/records.html", {
        "q": query, "page": Paginator(found, 50).get_page(request.GET.get("page")),
    })


# ---- Student "My Attendance" (SCRUM-19) ----------------------------------------------

def _student_module_stats(records_queryset):
    """Count Present, Late, Absent and compute attendance % for one module."""
    total = records_queryset.count()
    present = records_queryset.filter(status=AttendanceRecord.Status.PRESENT).count()
    late = records_queryset.filter(status=AttendanceRecord.Status.LATE).count()
    absent = records_queryset.filter(status=AttendanceRecord.Status.ABSENT).count()
    # Late counts as attended, matching AttendanceRecord.ATTENDED.
    attended = present + late
    percent = round((attended / total) * 100, 1) if total > 0 else None
    return {
        "total": total,
        "present": present,
        "late": late,
        "absent": absent,
        "percent": percent,
    }


@require_safe
def my_attendance(request):
    """List the logged-in student's modules with their attendance percentage."""
    if not request.user.is_student:
        raise PermissionDenied

    rules = get_system_settings()  # SCRUM-27: limit and current semester
    enrolments = (
        Enrolment.objects.filter(student=request.user)
        .select_related("module", "module__course")
        .order_by("module__code")
    )
    module_cards = []
    for enrolment in enrolments:
        # Filter by student=request.user AND ignore cancelled classes (SCRUM-26).
        records_qs = rules.in_semester(AttendanceRecord.objects.filter(
            student=request.user,
            session__module=enrolment.module,
            session__cancelled=False,
        ))
        module_cards.append({
            "module": enrolment.module,
            "stats": _student_module_stats(records_qs),
        })

    return render(request, "attendance/my_attendance.html", {
        "module_cards": module_cards,
        "low_attendance_percent": rules.low_attendance_percent,
        "settings": rules,
    })


@require_safe
def my_module_attendance(request, module_id):
    """Show every non-cancelled class the student attended, missed, or was late for."""
    if not request.user.is_student:
        raise PermissionDenied

    # Only allow modules this student is enrolled in (others get 404).
    enrolment = get_object_or_404(
        Enrolment.objects.select_related("module", "module__course"),
        student=request.user,
        module_id=module_id,
    )
    rules = get_system_settings()
    student_records = (
        rules.in_semester(AttendanceRecord.objects.filter(
            student=request.user,
            session__module=enrolment.module,
            session__cancelled=False,
        ))
        .select_related("session", "session__room")
        .order_by("-session__date", "-session__start_time")
    )
    return render(
        request,
        "attendance/my_module_attendance.html",
        {
            "module": enrolment.module,
            "records": student_records,
            "stats": _student_module_stats(student_records),
            "low_attendance_percent": rules.low_attendance_percent,
            "settings": rules,
        },
    )