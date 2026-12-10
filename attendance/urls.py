from django.urls import path

from . import checkin_views, views

app_name = "attendance"
urlpatterns = [
    path("", views.sheet, name="today"),
    path("class/<int:pk>/", views.sheet, name="sheet"),
    path("record/<int:pk>/correct/", views.correct, name="correct"),
    path("records/", views.records, name="records"),
    path("changes/", views.changes, name="changes"),
    path("my/", views.my_attendance, name="my"),
    path("my/<int:module_id>/", views.my_module_attendance, name="my-module"),
    # SCRUM-82: "I'm Present" check-in
    path("check-in/", checkin_views.check_in, name="check-in"),
    path("check-in/<int:pk>/", checkin_views.check_in_class, name="check-in-class"),
    path("class/<int:pk>/requests/", checkin_views.pending, name="check-in-pending"),
    path("class/<int:pk>/requests/<int:check_in_pk>/", checkin_views.decide, name="check-in-decide"),
]
