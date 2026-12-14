from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.contrib import messages
from django.urls import reverse
from django.utils.html import format_html
from django.shortcuts import get_object_or_404, redirect, render

from .models import User
from .forms import UserCreateForm, UserEditForm


def home(request):
    """Each role gets its own home page after login."""
    from core import dashboards  # SCRUM-103: summary cards on each home page

    user = request.user
    if not user.is_authenticated:
        return render(request, 'home.html')
    if user.is_admin_role:
        return render(request, 'home_admin.html', {'dash': dashboards.admin_dashboard(user)})
    if user.is_staff_member:
        return render(request, 'home_staff.html', {'dash': dashboards.staff_dashboard(user)})
    return render(request, 'home_student.html', {'dash': dashboards.student_dashboard(user)})

@login_required
def user_edit(request, pk):
    if not request.user.is_admin_role:
        raise PermissionDenied
    user = get_object_or_404(User, pk=pk)
    form = UserEditForm(request.POST or None, instance=user)
    # An admin must not lock themselves out of the system.
    if user == request.user:
        form.fields['role'].disabled = True
        form.fields['is_active'].disabled = True
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'User saved.')
        return redirect('accounts:user-list')
    return render(request, 'accounts/user_form.html', {'form': form, 'title': 'Edit user'})

@login_required
def user_list(request):
    # Only administrators may see this page.
    if not request.user.is_admin_role:
        raise PermissionDenied
    query = request.GET.get('q', '').strip()
    users = User.objects.select_related('division', 'course').order_by('username')
    if query:
        users = users.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) |
            Q(last_name__icontains=query) | Q(email__icontains=query)
        )
    headers = ['Username', 'Name', 'Role', 'Division / Course', 'Year', 'Active', 'Actions']
    rows = [
        [
            u.username,
            u.get_full_name(),
            u.get_staff_level_display() if u.staff_level else u.get_role_display(),
            u.division or u.course or '',
            u.year or '',
            'Yes' if u.is_active else 'Off',
            format_html('<a href="{}">Edit</a>', reverse('accounts:user-edit', args=[u.pk])),
        ]
        for u in users
    ]
    return render(request, 'accounts/user_list.html', {'headers': headers, 'rows': rows, 'q': query})

@login_required
def user_add(request):
    if not request.user.is_admin_role:
        raise PermissionDenied
    form = UserCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'User added.')
        return redirect('accounts:user-list')
    return render(request, 'accounts/user_form.html', {'form': form, 'title': 'Add user'})
