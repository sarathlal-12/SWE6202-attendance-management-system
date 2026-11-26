from django.contrib.auth.forms import UserCreationForm

from .models import User
from django import forms
from django.contrib.auth.forms import UserCreationForm

class UserEditForm(forms.ModelForm):
    """Change a user's details or role, or switch the account off."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'email',
                  'role', 'staff_level', 'division', 'course', 'year', 'is_active']
        labels = {'is_active': 'Account is active (untick to switch off)'}
class UserCreateForm(UserCreationForm):
    """Add a user: details, role, and a password typed twice."""

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['first_name', 'last_name', 'username', 'email',
                  'role', 'staff_level', 'division', 'course', 'year']