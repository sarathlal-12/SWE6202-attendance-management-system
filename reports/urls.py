from django.urls import path

from . import exports, views

app_name = "reports"
urlpatterns = [
    path("modules/<int:pk>/xlsx/", exports.module_export, {"file_type": "xlsx"}, name="module-excel"),
    path("modules/<int:pk>/pdf/", exports.module_export, {"file_type": "pdf"}, name="module-pdf"),
    path("", views.attendance_report, name="attendance"),
]
