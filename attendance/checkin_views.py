"""Student "I'm Present" check-in and the lecturer's pending requests panel (SCRUM-82)."""
import json

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from academics.models import ClassSession
from academics.staff_views import lecturer_classes

from .models import AttendanceRecord, CheckIn

APPROVED_REASON = 'Approved "I\'m Present" check-in'


def running_classes(student):
    """The student's classes that are running right now: today, started, not ended, not cancelled."""
    now = timezone.localtime()
    return ClassSession.objects.filter(
        date=now.date(), start_time__lte=now.time(), end_time__gt=now.time(), cancelled=False,
        # Enrolled on the module, and the module is in the student's own course (as on the sheet).
        module__enrolments__student=student, module__course_id=student.course_id,
    ).select_related("module", "room", "lecturer").distinct()


def student_only(request):
    if not request.user.is_student:
        raise PermissionDenied


@require_safe
def check_in(request):
    """The student's page: one "I'm Present" button per running class."""
    student_only(request)
    classes = list(running_classes(request.user))
    marks = {r.session_id: r for r in AttendanceRecord.objects.filter(student=request.user, session__in=classes)}
    requests = {c.session_id: c for c in CheckIn.objects.filter(student=request.user, session__in=classes)}
    rows = [{"session": s, "mark": marks.get(s.pk), "request": requests.get(s.pk)} for s in classes]
    template = "attendance/checkin_list.html" if request.headers.get("HX-Request") else "attendance/checkin.html"
    return render(request, template, {
        "rows": rows,
        # Keep checking for the lecturer's answer while a request is waiting.
        "waiting": any(r["request"] and r["request"].status == CheckIn.Status.PENDING for r in rows),
    })


@require_POST
def check_in_class(request, pk):
    student_only(request)
    # Only a running class the student is enrolled on; anything else is "not found".
    session = get_object_or_404(running_classes(request.user), pk=pk)
    if AttendanceRecord.objects.filter(session=session, student=request.user).exists():
        messages.info(request, "You are already marked for this class.")
    else:
        try:
            with transaction.atomic():
                CheckIn.objects.create(session=session, student=request.user)
        except IntegrityError:
            messages.info(request, "You already sent a request for this class.")
        else:
            messages.success(request, "Request sent. Your lecturer will approve it shortly.")
    return redirect("attendance:check-in")


def own_class(request, pk):
    if not request.user.is_lecturer:
        raise PermissionDenied
    return get_object_or_404(lecturer_classes(request.user), pk=pk)


def pending_panel(request, session, status=200, trigger=None):
    pending = session.check_ins.filter(status=CheckIn.Status.PENDING).select_related("student")
    response = render(request, "attendance/checkin_panel.html", {"session": session, "pending": pending},
                      status=status)
    if trigger:
        # Tells the sheet's JavaScript to tick "Present" for this student without a reload.
        response["HX-Trigger"] = json.dumps(trigger)
    return response


@require_safe
def pending(request, pk):
    """The lecturer's "Pending requests" panel. The sheet reloads it every few seconds."""
    return pending_panel(request, own_class(request, pk))


@require_POST
def decide(request, pk, check_in_pk):
    """Approve (mark Present) or decline (leave unmarked) one request."""
    session = own_class(request, pk)
    action = request.POST.get("action")
    # A class cancelled after the request was sent is never marked (SCRUM-26).
    if action not in ("approve", "decline") or (action == "approve" and session.cancelled):
        return pending_panel(request, session, status=400)
    trigger = None
    with transaction.atomic():
        request_ = get_object_or_404(
            CheckIn.objects.select_for_update().select_related("student"), pk=check_in_pk, session=session)
        if request_.status == CheckIn.Status.PENDING:  # already answered, e.g. in another tab: nothing to do
            request_.status = CheckIn.Status.APPROVED if action == "approve" else CheckIn.Status.DECLINED
            request_.decided_at, request_.decided_by = timezone.now(), request.user
            request_.save(update_fields=["status", "decided_at", "decided_by"])
            if action == "approve":
                record = AttendanceRecord.objects.select_for_update().filter(
                    session=session, student=request_.student).first()
                if record is None:
                    AttendanceRecord.objects.create(
                        session=session, student=request_.student, status=AttendanceRecord.Status.PRESENT)
                else:
                    # Already marked by hand: change it as a correction so it stays in the history (SCRUM-17).
                    record.correct(status=AttendanceRecord.Status.PRESENT, remark=record.remark,
                                   reason=APPROVED_REASON, user=request.user)
                trigger = {"checkinApproved": {"student": request_.student_id}}
    if request.headers.get("HX-Request"):
        return pending_panel(request, session, trigger=trigger)
    name = request_.student.get_full_name() or request_.student.username
    messages.success(request, f"{name} marked Present." if request_.status == CheckIn.Status.APPROVED
                     else f"Request from {name} declined.")
    return redirect("attendance:sheet", pk=session.pk)
