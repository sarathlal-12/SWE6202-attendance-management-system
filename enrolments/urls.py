from django.urls import path

from . import views

app_name = "enrolments"
urlpatterns = [
    path("", views.overview, name="overview"),
    path("student/<int:pk>/", views.student_modules, name="student-modules"),
    path("module/<int:pk>/", views.module_students, name="module-students"),
    path("<int:pk>/remove/", views.remove, name="remove"),
]
