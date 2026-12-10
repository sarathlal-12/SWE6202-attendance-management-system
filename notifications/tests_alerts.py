"""Tests for SCRUM-21: low attendance and consecutive absence alerts."""
from datetime import date

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord

P, A, L = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE


class LowAttendanceAlertTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="BCS")
        cls.course = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=cls.course, level=6, code="SWE6202", name="Agile")

        cls.lecturer = User.objects.create_user(
            "priya", first_name="Priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.course_manager = User.objects.create_user(
            "omar", first_name="Omar", role=User.Role.STAFF,
            staff_level=User.StaffLevel.COURSE_MANAGER, course=cls.course,
        )
        cls.student = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=cls.course, year=3, student_id="2400001",
        )
        cls.other_student = User.objects.create_user(
            "rahul", first_name="Rahul", course=cls.course, year=3, student_id="2400002",
        )

        room = Room.objects.create(name="B-204")
        cls.sessions = [
            ClassSession.objects.create(
                module=cls.module, date=date(2026, 11, d), start_time="09:00", end_time="10:00",
                room=room, lecturer=cls.lecturer,
            )
            for d in (2, 9, 16, 23)
        ]

    def test_student_alerted_when_attendance_drops_below_75(self):
        # 3 Present + 1 Absent = 75.0% -> NOT below 75%, so no alert.
        AttendanceRecord.objects.create(session=self.sessions[0], student=self.student, status=P)
        AttendanceRecord.objects.create(session=self.sessions[1], student=self.student, status=P)
        AttendanceRecord.objects.create(session=self.sessions[2], student=self.student, status=P)
        AttendanceRecord.objects.create(session=self.sessions[3], student=self.student, status=A)
        self.assertFalse(self.student.notifications.exists())

        # Correcting session[2] to Absent drops attendance to 50.0% -> alert created!
        record = AttendanceRecord.objects.get(session=self.sessions[2], student=self.student)
        record.correct(status=A, remark="", reason="Correction", user=self.lecturer)

        self.assertEqual(self.student.notifications.count(), 1)
        note = self.student.notifications.first()
        self.assertIn("Low attendance in SWE6202", note.message)
        self.assertIn("50.0%", note.message)
        self.assertFalse(note.read)
        self.assertEqual(len(mail.outbox), 0)

    def test_lecturer_and_course_manager_alerted_after_three_absences_in_a_row(self):
        AttendanceRecord.objects.create(session=self.sessions[0], student=self.student, status=P)
        AttendanceRecord.objects.create(session=self.sessions[1], student=self.student, status=A)
        AttendanceRecord.objects.create(session=self.sessions[2], student=self.student, status=A)
        # Only 2 in a row -> no staff alert yet.
        self.assertFalse(self.lecturer.notifications.exists())
        self.assertFalse(self.course_manager.notifications.exists())

        # 3rd absence in a row -> both lecturer and course manager alerted.
        AttendanceRecord.objects.create(session=self.sessions[3], student=self.student, status=A)
        self.assertEqual(self.lecturer.notifications.count(), 1)
        self.assertEqual(self.course_manager.notifications.count(), 1)
        self.assertIn("Fatima Ali", self.lecturer.notifications.first().message)
        self.assertIn("missed 3 classes in a row", self.course_manager.notifications.first().message)

    def test_broken_streak_does_not_alert_staff(self):
        # Absent, Absent, Present, Absent -> streak is only 1 (broken by Present).
        for session, status in zip(self.sessions, (A, A, P, A)):
            AttendanceRecord.objects.create(session=session, student=self.student, status=status)
        self.assertFalse(self.lecturer.notifications.exists())
        self.assertFalse(self.course_manager.notifications.exists())

    def test_unread_counter_shows_and_clears_when_marked_read(self):
        # 1 Absent = 0% -> triggers student low attendance alert.
        AttendanceRecord.objects.create(session=self.sessions[0], student=self.student, status=A)
        self.client.force_login(self.student)

        home = self.client.get(reverse("home"))
        self.assertContains(home, '<span class="badge text-bg-warning">1<span class="visually-hidden"> unread</span>')
        self.assertContains(home, "Low attendance in SWE6202")

        self.client.post(reverse("notifications:mark-all-read"))
        home_after = self.client.get(reverse("home"))
        self.assertNotContains(home_after, '<span class="badge text-bg-warning">')
        self.assertEqual(self.student.notifications.filter(read=False).count(), 0)