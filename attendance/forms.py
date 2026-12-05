from django import forms

from .models import AttendanceRecord


def reason_field(required=True):
    return forms.CharField(
        label="Reason for changes", required=required, max_length=200,
        help_text="Required if you change a saved mark or remark. Kept in the history.",
        widget=forms.TextInput(attrs={"placeholder": "e.g. student was marked absent by mistake"}),
    )


class SheetForm(forms.Form):
    """One status and one remark for every student in the class."""

    def __init__(self, *args, students, records, **kwargs):
        super().__init__(*args, **kwargs)
        self.students = students
        self.records = records
        for student in students:
            record = records.get(student.pk)
            name = student.get_full_name() or student.username
            self.fields[f"status_{student.pk}"] = forms.ChoiceField(
                choices=AttendanceRecord.Status.choices,
                widget=forms.RadioSelect(attrs={"class": "btn-check", "autocomplete": "off"}),
                initial=record.status if record else None,
                error_messages={"required": "Choose Present, Absent or Late."},
            )
            self.fields[f"remark_{student.pk}"] = forms.CharField(
                required=False, max_length=200,
                widget=forms.TextInput(attrs={
                    "class": "form-control form-control-sm",
                    "aria-label": f"Remark for {name}",
                    "placeholder": "e.g. told me in advance",
                }),
                initial=record.remark if record else "",
            )

        if records:
            # SCRUM-17: changing a saved mark needs a reason, which is kept in the history.
            self.fields["reason"] = reason_field(required=False)

    def changed_students(self):
        """Students whose saved mark or remark is being changed by this save."""
        return [
            s for s in self.students
            if s.pk in self.records and (
                self.cleaned_data.get(f"status_{s.pk}"), self.cleaned_data.get(f"remark_{s.pk}"),
            ) != (self.records[s.pk].status, self.records[s.pk].remark)
        ]

    def clean(self):
        cleaned = super().clean()
        if self.records and self.changed_students() and not cleaned.get("reason"):
            self.add_error("reason", "Give a reason for changing saved marks.")
        return cleaned

    def status_field(self, student):
        return self[f"status_{student.pk}"]

    def remark_field(self, student):
        return self[f"remark_{student.pk}"]


class CorrectionForm(forms.ModelForm):
    """Correct one saved mark. A reason is always required (SCRUM-17)."""

    reason = reason_field()

    class Meta:
        model = AttendanceRecord
        fields = ["status", "remark"]
        labels = {"status": "Attendance"}
        widgets = {"status": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = AttendanceRecord.Status.choices  # no empty "---------" choice
        self.fields["reason"].label = "Reason"
        self.fields["reason"].help_text = "Kept in the history with your name and the time."
        self.original = (self.instance.status, self.instance.remark)

    def clean(self):
        cleaned = super().clean()
        if (cleaned.get("status"), cleaned.get("remark", "")) == self.original:
            raise forms.ValidationError("Nothing was changed.")
        return cleaned
