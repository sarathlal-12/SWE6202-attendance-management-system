from django.urls import path

from . import views

app_name = "reports"
urlpatterns = [
    path("", views.attendance_report, name="attendance"),
    path("charts/", views.charts_dashboard, name="charts"),
    path("charts/<int:module_id>/", views.module_semester_chart, name="module-chart"),
]
