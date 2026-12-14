"""Tests for SCRUM-85: automatic absence emails, simulated (nothing is sent)."""
from datetime import date, timedelta

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord

from .models import SimulatedEmail

P, A, L = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE
TWO_DAYS, FOUR_WEEKS = SimulatedEmail.Kind.TWO_DAYS, SimulatedEmail.Kind.FOUR_WEEKS
START = date(2026, 11, 2)  # a Monday


class AbsenceEmailTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="BCS")
        course = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.agile = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile")
        cls.projects = Module.objects.create(course=course, level=6, code="SWE6203", name="Projects")
        cls.lecturer = User.objects.create_user(
            "priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.student = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", email="fatima@example.com", course=course, year=3)
        cls.room = Room.objects.create(name="B-204")

    def mark(self, day, status, module=None, hour=9, cancelled=False):
        session = ClassSession.objects.create(
            module=module or self.agile, date=day, start_time=f"{hour:02}:00", end_time=f"{hour:02}:30",
            room=self.room, lecturer=self.lecturer, cancelled=cancelled)
        return AttendanceRecord.objects.create(session=session, student=self.student, status=status)

    def weekly(self, statuses, start=START):
        return [self.mark(start + timedelta(weeks=week), status) for week, status in enumerate(statuses)]

    def emails(self):
        return list(SimulatedEmail.objects.order_by("pk").values_list("kind", "run_start"))

    def test_one_absent_day_sends_nothing(self):
        self.weekly([P, A])
        self.assertEqual(self.emails(), [])

    def test_two_absent_days_in_a_row_simulate_one_email(self):
        self.weekly([P, A, A])
        email = SimulatedEmail.objects.get()
        self.assertEqual((email.kind, email.run_start), (TWO_DAYS, date(2026, 11, 9)))
        self.assertEqual(email.to, "fatima@example.com")
        self.assertEqual(email.subject, "We missed you in class: 2 days absent")
        for text in ("Dear Fatima Ali", "SWE6202 Agile", "Mon 9 Nov 2026", "Mon 16 Nov 2026"):
            self.assertIn(text, email.body)
        self.assertEqual(mail.outbox, [])  # simulation: nothing is sent

    def test_present_or_late_between_absences_breaks_the_run(self):
        self.weekly([A, P, A, L, A])
        self.assertEqual(self.emails(), [])

    def test_a_day_counts_only_if_every_class_that_day_was_missed(self):
        self.mark(START, A, hour=9)
        self.mark(START, P, hour=14)
        self.mark(START + timedelta(days=1), A)
        self.assertEqual(self.emails(), [])

    def test_each_run_gets_the_email_once(self):
        records = self.weekly([A, A, A])
        records[1].save()  # saving or correcting again must not add a copy
        self.assertEqual(self.emails(), [(TWO_DAYS, START)])

    def test_more_than_four_weeks_sends_both_emails(self):
        self.weekly([A, A, A, A, A])  # 2 Nov to 30 Nov: exactly 28 days, not more
        self.assertEqual(self.emails(), [(TWO_DAYS, START)])
        self.mark(date(2026, 12, 1), A)  # 29 days
        self.assertEqual(self.emails(), [(TWO_DAYS, START), (FOUR_WEEKS, START)])
        four_weeks = SimulatedEmail.objects.get(kind=FOUR_WEEKS)
        self.assertIn("since Mon 2 Nov 2026", four_weeks.body)
        self.assertEqual(mail.outbox, [])

    def test_a_correction_ends_the_run_and_new_absences_start_a_new_one(self):
        records = self.weekly([A, A, A])
        records[2].status = P
        records[2].save()
        self.weekly([A, A], start=date(2026, 11, 23))
        self.assertEqual(self.emails(), [(TWO_DAYS, START), (TWO_DAYS, date(2026, 11, 23))])

    def test_cancelled_classes_are_ignored(self):
        self.mark(START, A)
        self.mark(START + timedelta(days=1), A, cancelled=True)
        self.assertEqual(self.emails(), [])

    def test_each_module_is_checked_on_its_own(self):
        self.mark(START, A, module=self.agile)
        self.mark(START + timedelta(days=1), A, module=self.projects)
        self.assertEqual(self.emails(), [])


class OutboxTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        AbsenceEmailTests.setUpTestData.__func__(cls)
        cls.student.first_name = "<b>Fatima</b>"
        cls.student.save()

    mark = AbsenceEmailTests.mark
    weekly = AbsenceEmailTests.weekly

    def test_only_administrators_see_the_outbox(self):
        self.weekly([A, A])
        email = SimulatedEmail.objects.get()
        for user in (self.lecturer, self.student):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("notifications:outbox")).status_code, 403)
                self.assertEqual(
                    self.client.get(reverse("notifications:outbox-email", args=[email.pk])).status_code, 403)

        self.client.force_login(self.admin)
        page = self.client.get(reverse("notifications:outbox"))
        self.assertContains(page, "Simulation only. No email is sent.")
        self.assertContains(page, reverse("notifications:outbox-email", args=[email.pk]))
        self.assertContains(self.client.get(reverse("home")), reverse("notifications:outbox"))

        detail = self.client.get(reverse("notifications:outbox-email", args=[email.pk]))
        self.assertContains(detail, "fatima@example.com")
        self.assertContains(detail, "&lt;b&gt;Fatima&lt;/b&gt;")  # names are escaped in the body
        self.assertNotContains(detail, "<b>Fatima</b>")
