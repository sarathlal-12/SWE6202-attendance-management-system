"""Forms for the class timetable (SCRUM-15)."""
from datetime import timedelta

from django import forms

from accounts.models import User
from .models import ClassSession, Room


class LecturerChoiceField(forms.ModelChoiceField):
    """Shows lecturers by name instead of "Name (Lecturer)"."""

    def label_from_instance(self, user):
        return user.get_full_name() or user.username


class ClassSessionForm(forms.ModelForm):
    """Add or change one class. When adding, it can also repeat the class weekly."""

    MAX_WEEKS = 15

    lecturer = LecturerChoiceField(queryset=User.objects.none())
    weeks = forms.IntegerField(
        label="Repeat weekly for", min_value=1, max_value=MAX_WEEKS, initial=1,
        help_text=f"Number of weeks, 1 to {MAX_WEEKS}. 1 = this date only; "
                  "12 = this date and the same day for the next 11 weeks.",
    )

    class Meta:
        model = ClassSession
        fields = ["module", "date", "start_time", "end_time", "room", "lecturer"]
        widgets = {
            # Phones and laptops show their own date and time pickers for these.
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "start_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "end_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        lecturers = User.objects.filter(
            role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER, is_active=True,
        )
        if self.instance.pk:
            # Keep the current lecturer selectable even if their account was switched off.
            lecturers = lecturers | User.objects.filter(pk=self.instance.lecturer_id)
        self.fields["lecturer"].queryset = lecturers.order_by("first_name", "last_name")
        if self.instance.pk:
            # Repeating only makes sense when creating classes.
            del self.fields["weeks"]

    def week_dates(self):
        """The date of every class this form will create (one per week)."""
        weeks = self.cleaned_data.get("weeks") or 1
        first = self.cleaned_data["date"]
        return [first + timedelta(weeks=n) for n in range(weeks)]

    def clean(self):
        cleaned = super().clean()
        # Week 1 is checked by the model itself. Here we check weeks 2, 3, ... for clashes too,
        # so a repeat is saved completely or not at all.
        if "weeks" in self.fields and not self.errors and cleaned.get("weeks", 1) > 1:
            # Django copies the form data onto the real record only after clean(),
            # so build a temporary, unsaved class to run the clash check with.
            probe = ClassSession(**{name: cleaned[name] for name in self.Meta.fields})
            if probe.end_time <= probe.start_time:
                return cleaned  # the model reports this error itself
            problems = []
            for week, day in enumerate(self.week_dates()[1:], start=2):
                for line in probe.clash_messages(date=day):
                    problems.append(f"Week {week} ({day:%a %d %b}): {line}")
            if problems:
                raise forms.ValidationError(problems)
        return cleaned


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name"]

    def clean_name(self):
        # Tidy extra spaces. Upper/lower case is already ignored by MySQL, so "b-204" and
        # "B-204" count as the same room and the second one is refused.
        return " ".join(self.cleaned_data["name"].split())
