from django.shortcuts import render


def home(request):
    """Landing page. Role-specific dashboards replace this in SCRUM-12."""
    return render(request, 'home.html')
