from django import forms

from .models import SystemSettings


class SystemSettingsForm(forms.ModelForm):
    class Meta:
        model = SystemSettings
        fields = ["low_attendance_percent", "semester_start", "semester_end"]
        widgets = {
            "semester_start": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "semester_end": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }
        help_texts = {
            "semester_start": "Reports, charts, My Attendance and alerts show this semester. "
                              "Leave both dates empty to show every class.",
        }
