from django import forms

from accounts.models import User


class StudentModulesForm(forms.Form):
    """Tick the modules one student takes. Only modules of their course are offered."""

    modules = forms.ModelMultipleChoiceField(
        queryset=None, required=False, widget=forms.CheckboxSelectMultiple,
        label="Modules", help_text="Untick a module to remove the student from it.",
    )

    def __init__(self, *args, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["modules"].queryset = student.course.modules.order_by("level", "code")


class AddStudentsForm(forms.Form):
    """Pick students from the module's course who are not on it yet."""

    students = forms.ModelMultipleChoiceField(
        queryset=None, widget=forms.CheckboxSelectMultiple, label="Students to add",
    )

    def __init__(self, *args, module, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["students"].queryset = (
            User.objects.filter(role=User.Role.STUDENT, course=module.course, is_active=True)
            .exclude(enrolments__module=module)
            .order_by("year", "last_name", "first_name")
        )
