from django.urls import path

from . import views
from .models import Course, Division, Module

app_name = "academics"
urlpatterns = [path("", views.catalogue, name="catalogue")]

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
