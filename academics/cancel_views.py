"""Cancel a class and tell its students (SCRUM-26)."""
from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import pluralize
from django.views.decorators.http import require_http_methods

from notifications.models import Notification

from .models import ClassSession
from .staff_views import class_enrolments


class CancelForm(forms.Form):
    reason = forms.CharField(
        max_length=200, label="Reason (students will see this)",
        widget=forms.TextInput(attrs={"placeholder": "For example: lecturer is ill"}),
    )


def cancel_message(session, reason):
    return (f"Cancelled: {session.module.code} on {session.date:%a %d %b %Y}, "
            f"{session.time_range} in {session.room}. Reason: {reason}")[:255]


@require_http_methods(["GET", "HEAD", "POST"])
def cancel_class(request, pk):
    """Administrators can cancel any class; a lecturer only their own (others are "not found")."""
    user = request.user
    classes = ClassSession.objects.select_related("module", "room")
    if user.is_admin_role:
        session = get_object_or_404(classes, pk=pk)
    elif user.is_lecturer:
        session = get_object_or_404(classes, pk=pk, lecturer=user)
    else:
        raise PermissionDenied
    back = "academics:timetable" if user.is_admin_role else "academics:staff-area"

    if session.cancelled:
        messages.info(request, "This class is already cancelled.")
        return redirect(back)

    form = CancelForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reason = form.cleaned_data["reason"]
        students = [e.student for e in class_enrolments(session)]
        with transaction.atomic():
            session.cancelled, session.cancel_reason = True, reason
            session.save(update_fields=["cancelled", "cancel_reason"])
            text = cancel_message(session, reason)
            Notification.objects.bulk_create(Notification(user=s, message=text) for s in students)
        messages.success(request, f"Class cancelled. {len(students)} student{pluralize(len(students))} notified.")
        return redirect(back)
    return render(request, "academics/cancel_class.html", {"session": session, "form": form, "back": back})
