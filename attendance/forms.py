from django import forms

from .models import AttendanceRecord


class SheetForm(forms.Form):
    """One status and one remark for every student in the class."""

    def __init__(self, *args, students, records, **kwargs):
        super().__init__(*args, **kwargs)
        self.students = students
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

    def status_field(self, student):
        return self[f"status_{student.pk}"]

    def remark_field(self, student):
        return self[f"remark_{student.pk}"]
