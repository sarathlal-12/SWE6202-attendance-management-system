from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from .emails import sample_emails
from .models import SimulatedEmail


@require_safe
def inbox(request):
    """The logged-in user's own notifications, newest first."""
    return render(request, "notifications/inbox.html", {
        "notifications": request.user.notifications.all()[:100],
    })


@require_POST
def mark_all_read(request):
    request.user.notifications.filter(read=False).update(read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications:inbox")


@require_safe
def email_preview(request):
    """SCRUM-84: what the two absence emails will look like. Staff and administrators only.

    Nothing is sent from here. Real sending is a later story (SCRUM-85).
    """
    if not (request.user.is_admin_role or request.user.is_staff_member):
        raise PermissionDenied
    return render(request, "notifications/email_preview.html", {"emails": sample_emails()})


def _admin_only(user):
    if not user.is_admin_role:
        raise PermissionDenied


@require_safe
def outbox(request):
    """SCRUM-85: every absence email the system would have sent. Administrators only.

    This is a simulation. Nothing is sent to anyone.
    """
    _admin_only(request.user)
    emails = SimulatedEmail.objects.select_related("student", "module")
    page = Paginator(emails, 50).get_page(request.GET.get("page"))
    return render(request, "notifications/outbox.html", {"page": page})


@require_safe
def outbox_email(request, pk):
    _admin_only(request.user)
    email = get_object_or_404(SimulatedEmail.objects.select_related("student", "module"), pk=pk)
    return render(request, "notifications/outbox_email.html", {"email": email})
