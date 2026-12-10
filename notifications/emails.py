"""Absence warning emails (SCRUM-84 mock-up).

Rules agreed with the team:
* absent 2 days in a row -> the "2 days absent" email;
* absent for more than 4 weeks -> the "4 weeks absent" email;
* a student who meets both rules gets both emails.

`build_email` only builds the text. Nothing here sends anything; SCRUM-85 will.
"""
from dataclasses import dataclass

from django.template.loader import render_to_string

TWO_DAYS = "two_days"
FOUR_WEEKS = "four_weeks"

SUBJECTS = {
    TWO_DAYS: "We missed you in class: 2 days absent",
    FOUR_WEEKS: "Important: you have been absent for more than 4 weeks",
}


@dataclass
class Email:
    kind: str
    to: str
    subject: str
    body: str  # HTML


def build_email(kind, *, student_name, student_email, module, absent_dates, contact):
    """One absence email, ready to show (or, later, to send)."""
    context = {
        "student_name": student_name, "module": module,
        "absent_dates": absent_dates, "contact": contact,
    }
    body = render_to_string(f"notifications/email/{kind}.html", context)
    return Email(kind=kind, to=student_email, subject=SUBJECTS[kind], body=body)


def sample_emails():
    """Both emails for a made-up student, for the preview page."""
    sample = {
        "student_name": "Sample Student",
        "student_email": "student@example.com",
        "module": "SWE6202 Agile Programming",
        "contact": "Student Services, Academic Centre RAK",
    }
    return [
        build_email(TWO_DAYS, absent_dates=["Mon 7 Dec 2026", "Tue 8 Dec 2026"], **sample),
        build_email(FOUR_WEEKS, absent_dates=["since Mon 9 Nov 2026"], **sample),
    ]
