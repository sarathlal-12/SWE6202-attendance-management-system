"""Top-level URL routes for the Attendance Management System."""
from django.contrib import admin
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path('', home, name='home'),
    path('academics/', include('academics.urls')),
    path('admin/', admin.site.urls),
    path('enrolments/', include('enrolments.urls')),
    path('users/', include('accounts.urls')),
    # Django's built-in login/logout/password views.
    # Their page templates are added in SCRUM-12.
    path('accounts/', include('django.contrib.auth.urls')),
]
