"""Tests for SCRUM-103: role dashboards, the shared layout and the CSS cache stamp."""
import re
from datetime import timedelta

from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

P, A = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT
HOME = reverse("home")


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="BCS")
        cls.swe = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.lecturer = User.objects.create_user(
            "priya", first_name="Priya", last_name="Shah",
            role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        cls.agile = Module.objects.create(course=cls.swe, level=6, code="SWE6202", name="Agile",
                                          assigned_lecturer=cls.lecturer)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.manager = User.objects.create_user(
            "omar", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER, course=cls.swe)
        cls.coordinator = User.objects.create_user(
            "aisha", role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR, division=division)
        cls.no_area = User.objects.create_user(
            "nocourse", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER)
        cls.good = User.objects.create_user("good", first_name="Maya", last_name="Carter", course=cls.swe, year=3)
        cls.poor = User.objects.create_user("poor", first_name="Leah", last_name="Brooks", course=cls.swe, year=3)
        room = Room.objects.create(name="B-204")
        today = timezone.localdate()
        cls.past = [ClassSession.objects.create(
            module=cls.agile, date=today - timedelta(weeks=week), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer) for week in (3, 2, 1)]
        cls.unmarked = ClassSession.objects.create(
            module=cls.agile, date=today - timedelta(days=1), start_time="11:00", end_time="12:00",
            room=room, lecturer=cls.lecturer)
        cls.upcoming = ClassSession.objects.create(
            module=cls.agile, date=today + timedelta(days=2), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer)
        for student in (cls.good, cls.poor):
            Enrolment.objects.create(student=student, module=cls.agile)
        for session, mark in zip(cls.past, (P, A, A)):
            AttendanceRecord.objects.create(session=session, student=cls.good, status=P)
            AttendanceRecord.objects.create(session=session, student=cls.poor, status=mark)

    def home(self, user):
        self.client.force_login(user)
        response = self.client.get(HOME)
        self.assertEqual(response.status_code, 200)
        return response

    def test_admin_dashboard(self):
        page = self.home(self.admin)
        dash = page.context["dash"]
        self.assertEqual(dash["summary"]["percent"], 66.7)  # 4 of 6 marks attended
        self.assertEqual(dash["summary"]["at_risk_count"], 1)
        self.assertEqual(dash["students"], 2)
        self.assertContains(page, "Students below 75%")
        self.assertContains(page, "Leah Brooks")
        self.assertNotContains(page, "Maya Carter")

    def test_lecturer_dashboard(self):
        page = self.home(self.lecturer)
        dash = page.context["dash"]
        self.assertTrue(dash["has_area"])
        self.assertEqual(dash["unmarked"], 1)
        self.assertEqual(dash["modules"], 1)
        self.assertContains(page, "Not marked yet")
        self.assertContains(page, "Leah Brooks")

    def test_course_manager_and_coordinator_dashboards(self):
        for user in (self.manager, self.coordinator):
            with self.subTest(user=user.username):
                dash = self.home(user).context["dash"]
                self.assertTrue(dash["has_area"])
                self.assertEqual(dash["students"], 2)
                self.assertEqual(dash["summary"]["at_risk_count"], 1)

    def test_staff_with_no_area_still_gets_a_home_page(self):
        page = self.home(self.no_area)
        self.assertFalse(page.context["dash"]["has_area"])
        self.assertContains(page, "Ask an administrator to check your staff assignment.")

    def test_student_dashboard_shows_only_their_own_numbers(self):
        page = self.home(self.poor)
        dash = page.context["dash"]
        self.assertEqual(dash["percent"], 33.3)
        self.assertEqual(dash["absences"], 2)
        self.assertEqual(dash["below"], 1)
        self.assertEqual(list(dash["upcoming"]), [self.upcoming])
        self.assertNotContains(page, "Maya Carter")
        self.assertContains(page, reverse("attendance:my-module", args=[self.agile.pk]))


class LayoutTests(TestCase):
    def test_css_link_has_a_cache_stamp(self):
        page = self.client.get(reverse("login"))
        self.assertRegex(page.content.decode(), r'/static/css/theme\.css\?v=[0-9a-f]{10}"')

    def test_stamp_changes_with_the_file_contents(self):
        rendered = Template("{% load ui %}{% versioned_static 'css/theme.css' %}").render(Context())
        self.assertTrue(re.fullmatch(r"/static/css/theme\.css\?v=[0-9a-f]{10}", rendered))
        missing = Template("{% load ui %}{% versioned_static 'css/nope.css' %}").render(Context())
        self.assertEqual(missing, "/static/css/nope.css")

    def test_sidebar_menu_and_top_bar_for_a_signed_in_user(self):
        user = User.objects.create_user("lina", first_name="Lina", last_name="Haddad")
        self.client.force_login(user)
        page = self.client.get(HOME)
        self.assertContains(page, 'id="main-menu"')
        self.assertContains(page, "offcanvas-lg")
        self.assertContains(page, 'aria-label="Notifications"')
        self.assertContains(page, "img/uogm-logo-white.png")
        self.assertContains(page, "hx-headers=")  # HTMX POSTs still send the CSRF token

    def test_login_page_shows_both_logos(self):
        page = self.client.get(reverse("login"))
        self.assertContains(page, "img/uogm-logo.png")
        self.assertContains(page, "img/winc-logo.png")
        self.assertNotContains(page, 'id="main-menu"')
