from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.forms import modelform_factory
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .models import Course, Division, Module


@login_required
def catalogue(request):
    if not request.user.is_admin_role:
        raise PermissionDenied
    query = request.GET.get("q", "").strip()
    divisions = Division.objects.all()
    courses = Course.objects.select_related("division")
    modules = Module.objects.select_related("course__division")
    if query:
        divisions = divisions.filter(name__icontains=query)
        courses = courses.filter(Q(code__icontains=query) | Q(name__icontains=query) |
                                 Q(division__name__icontains=query))
        match = (Q(code__icontains=query) | Q(name__icontains=query) |
                 Q(course__code__icontains=query) | Q(course__name__icontains=query) |
                 Q(course__division__name__icontains=query))
        # A numeric search can also match the module level exactly.
        if query.isascii() and query.isdigit() and len(query) <= 5:
            match |= Q(level=int(query))
        modules = modules.filter(match)
    return render(request, "academics/catalogue.html", {
        "q": query, "divisions": divisions, "courses": courses, "modules": modules,
    })


@login_required
@require_http_methods(["GET", "POST"])
def edit(request, model, fields, pk=None):
    if not request.user.is_admin_role:
        raise PermissionDenied
    # An existing record fills the edit form. An add form starts empty.
    instance = get_object_or_404(model, pk=pk) if pk is not None else None
    form_class = modelform_factory(model, fields=fields)
    form = form_class(request.POST if request.method == "POST" else None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{model.__name__} saved.")
        return redirect("academics:catalogue")
    action = "Edit" if instance else "Add"
    return render(request, "academics/edit.html", {"form": form, "title": f"{action} {model.__name__.lower()}"})


@login_required
@require_http_methods(["GET", "POST"])
def remove(request, model, pk):
    if not request.user.is_admin_role:
        raise PermissionDenied
    item = get_object_or_404(model, pk=pk)
    if request.method == "POST":
        try:
            item.delete()
        except ProtectedError:
            # Keep the record and tell the admin why it could not be removed.
            messages.error(request, "This record is still in use. Reassign its linked records first.")
        else:
            messages.success(request, f"{model.__name__} removed.")
        return redirect("academics:catalogue")
    return render(request, "academics/remove.html", {"item": item})
