from django.urls import path

from . import views

app_name = "attendance"
urlpatterns = [
    path("", views.sheet, name="today"),
    path("class/<int:pk>/", views.sheet, name="sheet"),
]
