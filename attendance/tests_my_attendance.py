from datetime import date

from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from enrolments.models import Enrolment
from .models import AttendanceRecord

PASSWORD = "a-strong-pass-123"


class StudentMyAttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="BCS")
        course = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.mod1 = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile Programming")
        cls.mod2 = Module.objects.create(course=course, level=6, code="SWE6203", name="Cloud Systems")
        room = Room.objects.create(name="B-204")

        cls.lecturer = User.objects.create_user(
            "lec1", password=PASSWORD, role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.student_a = User.objects.create_user(
            "student_a", password=PASSWORD, role=User.Role.STUDENT, course=course, year=3, student_id="2400010",
        )
        cls.student_b = User.objects.create_user(
            "student_b", password=PASSWORD, role=User.Role.STUDENT, course=course, year=3, student_id="2400011",
        )

        # Student A only takes mod1; Student B takes both mod1 and mod2.
        Enrolment.objects.create(student=cls.student_a, module=cls.mod1)
        Enrolment.objects.create(student=cls.student_b, module=cls.mod1)
        Enrolment.objects.create(student=cls.student_b, module=cls.mod2)

        s1 = ClassSession.objects.create(module=cls.mod1, date=date(2026, 9, 1), start_time="09:00", end_time="10:00", room=room, lecturer=cls.lecturer)
        s2 = ClassSession.objects.create(module=cls.mod1, date=date(2026, 9, 8), start_time="09:00", end_time="10:00", room=room, lecturer=cls.lecturer)
        s3 = ClassSession.objects.create(module=cls.mod1, date=date(2026, 9, 15), start_time="09:00", end_time="10:00", room=room, lecturer=cls.lecturer)
        s_cancelled = ClassSession.objects.create(
            module=cls.mod1, date=date(2026, 9, 22), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer, cancelled=True,
        )
        s4 = ClassSession.objects.create(module=cls.mod2, date=date(2026, 9, 2), start_time="11:00", end_time="12:00", room=room, lecturer=cls.lecturer)

        # Student A: 1 Present + 1 Late + 1 Absent = 2/3 = 66.7%.
        # Cancelled session must NOT count even if a record existed.
        AttendanceRecord.objects.create(session=s1, student=cls.student_a, status=AttendanceRecord.Status.PRESENT)
        AttendanceRecord.objects.create(session=s2, student=cls.student_a, status=AttendanceRecord.Status.LATE, remark="Traffic")
        AttendanceRecord.objects.create(session=s3, student=cls.student_a, status=AttendanceRecord.Status.ABSENT)
        AttendanceRecord.objects.create(session=s_cancelled, student=cls.student_a, status=AttendanceRecord.Status.ABSENT, remark="Cancelled mark")

        # Student B: 100% in mod1, 0% in mod2.
        AttendanceRecord.objects.create(session=s1, student=cls.student_b, status=AttendanceRecord.Status.PRESENT)
        AttendanceRecord.objects.create(session=s4, student=cls.student_b, status=AttendanceRecord.Status.ABSENT, remark="Other student note")

    def test_student_sees_own_modules_and_percentage(self):
        self.client.force_login(self.student_a)
        resp = self.client.get(reverse("attendance:my"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "SWE6202")
        self.assertContains(resp, "66.7%")
        self.assertNotContains(resp, "SWE6203")

    def test_student_sees_attended_late_and_missed_classes_excluding_cancelled(self):
        self.client.force_login(self.student_a)
        resp = self.client.get(reverse("attendance:my-module", args=[self.mod1.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Attended")
        self.assertContains(resp, "Late")
        self.assertContains(resp, "Missed")
        self.assertContains(resp, "Traffic")
        self.assertNotContains(resp, "Cancelled mark")

    def test_student_only_sees_own_records(self):
        self.client.force_login(self.student_a)
        # Cannot open another student's module.
        self.assertEqual(self.client.get(reverse("attendance:my-module", args=[self.mod2.pk])).status_code, 404)
        # On shared module mod1, Student A only sees their own 66.7%, never Student B's 100% or remark.
        resp = self.client.get(reverse("attendance:my-module", args=[self.mod1.pk]))
        self.assertContains(resp, "66.7%")
        self.assertNotContains(resp, "100.0%")
        self.assertNotContains(resp, "Other student note")

    def test_non_student_and_anonymous_blocked(self):
        self.assertEqual(self.client.get(reverse("attendance:my")).status_code, 302)
        self.client.force_login(self.lecturer)
        self.assertEqual(self.client.get(reverse("attendance:my")).status_code, 403)