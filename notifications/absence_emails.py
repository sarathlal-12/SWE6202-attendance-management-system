"""Automatic absence emails, simulated (SCRUM-85).

Rules, checked for one student in one module every time a mark is saved:

* **2 days in a row:** the student was absent from every class on 2 class days in a row
  (days the module had a class the student was marked for). Late or Present ends the run.
* **More than 4 weeks:** the same absence run covers more than 28 days, from its first
  absent class to its latest one. Class dates are used, not today's date.
* A student who meets both rules gets both emails.

Nothing is sent. Each email is stored as a `SimulatedEmail` and shown in the Email outbox.
A run gets each email once; a Present or Late mark ends it, and the next absences start a
new run with new emails.
"""
import logging

from attendance.models import AttendanceRecord

from .emails import FOUR_WEEKS, TWO_DAYS, build_email
from .models import SimulatedEmail

logger = logging.getLogger(__name__)

CONTACT = "Student Services, Academic Centre RAK"
FOUR_WEEKS_DAYS = 28


def day_label(day):
    return f"{day:%a} {day.day} {day:%b %Y}"


def current_absence_run(student, module):
    """The class days at the end of this student's record where they missed every class.

    Returns the days oldest first, or an empty list if the latest class day was not a miss.
    """
    days = {}
    marks = AttendanceRecord.objects.filter(
        student=student, session__module=module, session__cancelled=False,
    ).values_list("session__date", "status")
    for day, status in marks:
        days[day] = days.get(day, True) and status == AttendanceRecord.Status.ABSENT

    run = []
    for day in sorted(days, reverse=True):
        if not days[day]:
            break
        run.append(day)
    return run[::-1]


def check_absence_emails(student, module):
    """Store any absence email this student should now get for this module."""
    run = current_absence_run(student, module)
    if len(run) < 2:
        return []

    due = [(TWO_DAYS, [day_label(day) for day in run[:2]])]
    if (run[-1] - run[0]).days > FOUR_WEEKS_DAYS:
        due.append((FOUR_WEEKS, [f"since {day_label(run[0])}"]))

    created = []
    for kind, absent_dates in due:
        if SimulatedEmail.objects.filter(student=student, module=module, kind=kind, run_start=run[0]).exists():
            continue
        email = build_email(
            kind,
            student_name=student.get_full_name() or student.username,
            student_email=student.email,
            module=f"{module.code} {module.name}",
            absent_dates=absent_dates,
            contact=CONTACT,
        )
        stored, new = SimulatedEmail.objects.get_or_create(
            student=student, module=module, kind=kind, run_start=run[0],
            defaults={"to": email.to, "subject": email.subject, "body": email.body},
        )
        if new:
            logger.info("Simulated absence email (not sent): %s", stored)
            created.append(stored)
    return created
