from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .forms import SystemSettingsForm
from .models import get_system_settings


@require_http_methods(["GET", "HEAD", "POST"])
def system_settings(request):
    """SCRUM-27: administrators change the low-attendance limit and the semester dates."""
    if not request.user.is_admin_role:
        raise PermissionDenied
    form = SystemSettingsForm(request.POST or None, instance=get_system_settings())
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        saved.updated_by = request.user
        saved.save()
        messages.success(request, "Settings saved. They apply straight away.")
        return redirect("core:settings")
    return render(request, "core/settings.html", {"form": form, "current": form.instance})
