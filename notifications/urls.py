from django.urls import path

from . import views

app_name = "notifications"
urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("read/", views.mark_all_read, name="mark-all-read"),
    path("emails/", views.email_preview, name="email-preview"),
    path("outbox/", views.outbox, name="outbox"),  # SCRUM-85
    path("outbox/<int:pk>/", views.outbox_email, name="outbox-email"),
]
