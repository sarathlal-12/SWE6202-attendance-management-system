from django.urls import path

from . import staff_views, views
from .models import Course, Division, Module

app_name = "academics"
urlpatterns = [path("", views.catalogue, name="catalogue")]
urlpatterns += [
    path("staff/", staff_views.staff_area, name="staff-area"),
    path("staff/modules/<int:pk>/assign/", staff_views.assign_lecturer, name="assign-lecturer"),
    path("staff/classes/<int:pk>/", staff_views.staff_class_students, name="staff-class-students"),
]

# Each route picks the model and the fields the form can change.
for model, fields in (
    (Division, ["name"]),
    (Course, ["division", "code", "name"]),
    (Module, ["course", "level", "code", "name"]),
):
    slug = model._meta.model_name
    options = {"model": model, "fields": fields}
    urlpatterns.append(path(f"{slug}/add/", views.edit, options, name=f"{slug}-add"))
    urlpatterns.append(path(f"{slug}/<int:pk>/edit/", views.edit, options, name=f"{slug}-edit"))
    if model in (Division, Course):
        urlpatterns.append(path(f"{slug}/<int:pk>/remove/", views.remove, {"model": model}, name=f"{slug}-remove"))

# SCRUM-15: class timetable and rooms.
from . import cancel_views, timetable_views  # noqa: E402

urlpatterns += [
    path("timetable/", timetable_views.timetable, name="timetable"),
    path("timetable/add/", timetable_views.class_edit, name="class-add"),
    path("timetable/<int:pk>/edit/", timetable_views.class_edit, name="class-edit"),
    path("timetable/<int:pk>/remove/", timetable_views.class_remove, name="class-remove"),
    path("classes/<int:pk>/cancel/", cancel_views.cancel_class, name="class-cancel"),
    path("rooms/add/", timetable_views.room_edit, name="room-add"),
    path("rooms/<int:pk>/edit/", timetable_views.room_edit, name="room-edit"),
    path("rooms/<int:pk>/remove/", timetable_views.room_remove, name="room-remove"),
]
