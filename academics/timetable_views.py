"""Pages for the class timetable and the room list (SCRUM-15). Administrators only."""
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from .forms import ClassSessionForm, RoomForm
from .models import ClassSession, Room


def admin_only(view):
    """Only Administrators may manage the timetable. (Login is already required everywhere.)"""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin_role:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


@admin_only
def timetable(request):
    """All classes in date order. Shows upcoming classes unless "Show past classes" is ticked."""
    query = request.GET.get("q", "").strip()
    show_past = request.GET.get("past") == "1"
    sessions = ClassSession.objects.select_related("module", "room", "lecturer")
    if not show_past:
        sessions = sessions.filter(date__gte=timezone.localdate())
    if query:
        sessions = sessions.filter(
            Q(module__code__icontains=query) | Q(module__name__icontains=query) |
            Q(room__name__icontains=query) |
            Q(lecturer__first_name__icontains=query) | Q(lecturer__last_name__icontains=query) |
            Q(lecturer__username__icontains=query)
        )
    page = Paginator(sessions, 50).get_page(request.GET.get("page"))
    headers = ["Date", "Time", "Module", "Room", "Lecturer", "Actions"]
    rows = [
        [
            f"{s.date:%a %d %b %Y}",
            s.time_range,
            format_html("{} — {}{}", s.module.code, s.module.name,
                        format_html(' <span class="badge text-bg-danger">Cancelled</span>') if s.cancelled else ""),
            s.room.name,
            s.lecturer.get_full_name() or s.lecturer.username,
            format_html('<a href="{}">Edit</a> · <a href="{}">Remove</a>{}',
                        reverse("academics:class-edit", args=[s.pk]),
                        reverse("academics:class-remove", args=[s.pk]),
                        "" if s.cancelled else format_html(' · <a href="{}">Cancel</a>',
                                                           reverse("academics:class-cancel", args=[s.pk]))),
        ]
        for s in page
    ]
    room_rows = [
        [room.name, format_html('<a href="{}">Edit</a> · <a href="{}">Remove</a>',
                                reverse("academics:room-edit", args=[room.pk]),
                                reverse("academics:room-remove", args=[room.pk]))]
        for room in Room.objects.all()
    ]
    return render(request, "academics/timetable.html", {
        "q": query, "show_past": show_past, "page": page, "headers": headers, "rows": rows,
        "room_headers": ["Room", "Actions"], "room_rows": room_rows,
    })


@admin_only
@require_http_methods(["GET", "POST"])
def class_edit(request, pk=None):
    """Add a class (optionally repeating weekly), or change one existing class."""
    instance = get_object_or_404(ClassSession, pk=pk) if pk else None
    form = ClassSessionForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        if instance:
            form.save()
            messages.success(request, "Class saved.")
        else:
            dates = form.week_dates()
            # All weeks are saved together, or none at all if anything goes wrong.
            with transaction.atomic():
                for day in dates:
                    data = {name: form.cleaned_data[name] for name in ClassSessionForm.Meta.fields}
                    ClassSession.objects.create(**{**data, "date": day})
            messages.success(request, "Class added." if len(dates) == 1
                             else f"{len(dates)} weekly classes added.")
        return redirect("academics:timetable")
    if not Room.objects.exists():
        messages.warning(request, "Add a room first (Timetable → Add room).")
    title = "Change class" if instance else "Add class"
    return render(request, "academics/class_form.html", {"form": form, "title": title})


@admin_only
@require_http_methods(["GET", "POST"])
def class_remove(request, pk):
    session = get_object_or_404(ClassSession.objects.select_related("module", "room"), pk=pk)
    if request.method == "POST":
        try:
            session.delete()
        except ProtectedError:
            # Later stories (attendance) will protect classes that already have records.
            messages.error(request, "This class already has attendance records, so it cannot be removed.")
        else:
            messages.success(request, "Class removed.")
        return redirect("academics:timetable")
    return render(request, "academics/timetable_remove.html", {"item": session, "what": "class"})


@admin_only
@require_http_methods(["GET", "POST"])
def room_edit(request, pk=None):
    instance = get_object_or_404(Room, pk=pk) if pk else None
    form = RoomForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Room saved.")
        return redirect("academics:timetable")
    title = "Change room" if instance else "Add room"
    return render(request, "academics/class_form.html", {"form": form, "title": title})


@admin_only
@require_http_methods(["GET", "POST"])
def room_remove(request, pk):
    room = get_object_or_404(Room, pk=pk)
    if request.method == "POST":
        try:
            room.delete()
        except ProtectedError:
            messages.error(request, "This room still has classes. Move or remove them first.")
        else:
            messages.success(request, "Room removed.")
        return redirect("academics:timetable")
    return render(request, "academics/timetable_remove.html", {"item": room, "what": "room"})
