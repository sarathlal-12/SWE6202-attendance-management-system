from django.urls import path

from . import views

app_name = "attendance"
urlpatterns = [
    path("", views.sheet, name="today"),
    path("class/<int:pk>/", views.sheet, name="sheet"),
    path("record/<int:pk>/correct/", views.correct, name="correct"),
    path("records/", views.records, name="records"),
    path("changes/", views.changes, name="changes"),
]
