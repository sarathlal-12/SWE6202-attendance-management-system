"""Top-level URL routes for the Attendance Management System."""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path('', home, name='home'),
    path('academics/', include('academics.urls')),
    path('admin/', admin.site.urls),
    path('attendance/', include('attendance.urls')),
    path('enrolments/', include('enrolments.urls')),
    path('notifications/', include('notifications.urls')),
    path('reports/', include('reports.urls')),
    path('settings/', include('core.urls')),  # SCRUM-27
    path('users/', include('accounts.urls')),
    # SCRUM-12: log in and log out. There is no email password reset;
    # an Administrator sets a new password on the Users page instead.
    path('accounts/login/', auth_views.LoginView.as_view(redirect_authenticated_user=True),
         name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
]
