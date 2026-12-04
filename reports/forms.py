from django import forms

from accounts.models import User


class ClassChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, session):
        return f"{session.module.code} · {session.date:%d %b %Y} · {session.time_range}"


class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, student):
        name = student.get_full_name() or student.username
        return f"{name} ({student.student_id})" if student.student_id else name


class ReportForm(forms.Form):
    """Every choice is optional. Leaving them all empty gives the whole of the user's area."""

    module = forms.ModelChoiceField(queryset=None, required=False, empty_label="All modules")
    date_from = forms.DateField(required=False, label="From", widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, label="To", widget=forms.DateInput(attrs={"type": "date"}))
    session = ClassChoiceField(queryset=None, required=False, label="Class", empty_label="All classes")
    student = StudentChoiceField(queryset=None, required=False, empty_label="All students")

    def __init__(self, *args, sessions, modules, **kwargs):
        super().__init__(*args, **kwargs)
        # Only things inside the user's own area can be chosen, so a typed-in id
        # from someone else's area is refused as "not one of the available choices".
        self.fields["module"].queryset = modules
        self.fields["session"].queryset = sessions.select_related("module").order_by("-date", "-start_time")
        self.fields["student"].queryset = User.objects.filter(
            role=User.Role.STUDENT, attendance__session__in=sessions,
        ).distinct().order_by("last_name", "first_name", "username")

    def clean(self):
        data = super().clean()
        start, end = data.get("date_from"), data.get("date_to")
        if start and end and start > end:
            raise forms.ValidationError("The 'From' date must be on or before the 'To' date.")
        return data
