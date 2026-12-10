from datetime import date

from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord

P, A, L = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE


class ModuleChartsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        bcs = Division.objects.create(name="BCS")
        biz = Division.objects.create(name="Business")
        cls.swe = Course.objects.create(division=bcs, code="SWE", name="Software Engineering")
        cls.cyb = Course.objects.create(division=bcs, code="CYB", name="Cyber Security")
        cls.bba = Course.objects.create(division=biz, code="BBA", name="Business")

        cls.agile = Module.objects.create(course=cls.swe, level=6, code="SWE6202", name="Agile")
        cls.crypto = Module.objects.create(course=cls.cyb, level=6, code="CYB6001", name="Crypto")
        cls.market = Module.objects.create(course=cls.bba, level=6, code="BBA6001", name="Marketing")

        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.coordinator = User.objects.create_user(
            "coord", role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR, division=bcs,
        )
        cls.manager = User.objects.create_user(
            "manager", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER, course=cls.swe,
        )
        cls.lecturer = User.objects.create_user(
            "priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.student = User.objects.create_user("fatima", course=cls.swe, year=3, student_id="2400001")

        room = Room.objects.create(name="B-204")
        s1 = ClassSession.objects.create(
            module=cls.agile, date=date(2026, 11, 2), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer,
        )
        s_cancelled = ClassSession.objects.create(
            module=cls.agile, date=date(2026, 11, 9), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer, cancelled=True,
        )
        s_crypto = ClassSession.objects.create(
            module=cls.crypto, date=date(2026, 11, 3), start_time="11:00", end_time="12:00",
            room=room, lecturer=cls.lecturer,
        )
        # Note: s_crypto taught by same lecturer just for data; let's use another lecturer for market.
        other_lec = User.objects.create_user(
            "james", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        s_market = ClassSession.objects.create(
            module=cls.market, date=date(2026, 11, 4), start_time="13:00", end_time="14:00",
            room=room, lecturer=other_lec,
        )

        AttendanceRecord.objects.create(session=s1, student=cls.student, status=P)
        AttendanceRecord.objects.create(session=s_cancelled, student=cls.student, status=A)
        AttendanceRecord.objects.create(session=s_crypto, student=cls.student, status=L)
        AttendanceRecord.objects.create(session=s_market, student=cls.student, status=P)

    def test_admin_sees_all_modules_and_comparison_chart(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("reports:charts"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Compare Modules in Your Area")
        self.assertContains(resp, "SWE6202")
        self.assertContains(resp, "CYB6001")
        self.assertContains(resp, "BBA6001")

    def test_coordinator_only_sees_their_division(self):
        self.client.force_login(self.coordinator)
        resp = self.client.get(reverse("reports:charts"))
        self.assertContains(resp, "Compare Modules in Your Area")
        self.assertContains(resp, "SWE6202")
        self.assertContains(resp, "CYB6001")
        self.assertNotContains(resp, "BBA6001")
        self.assertEqual(self.client.get(reverse("reports:module-chart", args=[self.market.pk])).status_code, 404)

    def test_course_manager_only_sees_their_course(self):
        self.client.force_login(self.manager)
        resp = self.client.get(reverse("reports:charts"))
        self.assertContains(resp, "Compare Modules in Your Area")
        self.assertContains(resp, "SWE6202")
        self.assertNotContains(resp, "CYB6001")
        self.assertEqual(self.client.get(reverse("reports:module-chart", args=[self.crypto.pk])).status_code, 404)

    def test_lecturer_sees_only_own_modules_without_comparison(self):
        self.client.force_login(self.lecturer)
        resp = self.client.get(reverse("reports:charts"))
        self.assertNotContains(resp, "Compare Modules in Your Area")
        self.assertContains(resp, "SWE6202")
        self.assertNotContains(resp, "BBA6001")
        self.assertEqual(self.client.get(reverse("reports:module-chart", args=[self.market.pk])).status_code, 404)

    def test_semester_chart_excludes_cancelled_classes(self):
        self.client.force_login(self.manager)
        resp = self.client.get(reverse("reports:module-chart", args=[self.agile.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "02 Nov 2026")
        self.assertNotContains(resp, "09 Nov 2026")

    def test_student_cannot_view_charts(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("reports:charts")).status_code, 403)