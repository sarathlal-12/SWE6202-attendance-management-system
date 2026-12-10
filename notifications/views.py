from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_safe

from .emails import sample_emails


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
