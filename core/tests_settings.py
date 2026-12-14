"""Tests for SCRUM-27: system settings for the low-attendance limit and semester dates."""
from datetime import date

from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment
from notifications.models import Notification

from .models import SystemSettings, get_system_settings

P, A, L = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE
URL = reverse("core:settings")


class SettingsTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="BCS")
        cls.swe = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.agile = Module.objects.create(course=cls.swe, level=6, code="SWE6202", name="Agile")
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.lecturer = User.objects.create_user(
            "priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        cls.manager = User.objects.create_user(
            "omar", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER, course=cls.swe)
        cls.coordinator = User.objects.create_user(
            "aisha", role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR, division=division)
        cls.student = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=cls.swe, year=3)
        Enrolment.objects.create(student=cls.student, module=cls.agile)
        room = Room.objects.create(name="B-204")
        # October class (old semester), then four November classes: P, P, L, A -> 75%.
        cls.october = ClassSession.objects.create(
            module=cls.agile, date=date(2026, 10, 5), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer)
        cls.november = [ClassSession.objects.create(
            module=cls.agile, date=date(2026, 11, day), start_time="09:00", end_time="10:00",
            room=room, lecturer=cls.lecturer) for day in (2, 9, 16, 23)]

    def mark(self, session, status):
        return AttendanceRecord.objects.create(session=session, student=self.student, status=status)

    def set_rules(self, percent=75, start=None, end=None):
        SystemSettings.objects.update_or_create(pk=1, defaults={
            "low_attendance_percent": percent, "semester_start": start, "semester_end": end})


class SettingsPageTests(SettingsTestData):
    def test_defaults_are_75_percent_and_no_semester(self):
        rules = get_system_settings()
        self.assertEqual(rules.low_attendance_percent, 75)
        self.assertFalse(rules.has_semester)

    def test_only_administrators_can_open_the_page(self):
        for user in (self.lecturer, self.manager, self.coordinator, self.student):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(URL).status_code, 403)
                self.assertEqual(self.client.post(URL, {"low_attendance_percent": 10}).status_code, 403)
        self.assertEqual(get_system_settings().low_attendance_percent, 75)

        self.client.force_login(self.admin)
        page = self.client.get(URL)
        self.assertContains(page, "Low-attendance limit: <strong>75%</strong>", html=False)
        self.assertContains(self.client.get(reverse("home")), f'href="{URL}">Settings</a>')

    def test_administrator_saves_settings(self):
        self.client.force_login(self.admin)
        response = self.client.post(URL, {
            "low_attendance_percent": 60, "semester_start": "2026-11-01", "semester_end": "2027-01-31",
        })
        self.assertRedirects(response, URL)
        rules = get_system_settings()
        self.assertEqual(rules.low_attendance_percent, 60)
        self.assertEqual((rules.semester_start, rules.semester_end), (date(2026, 11, 1), date(2027, 1, 31)))
        self.assertEqual(rules.updated_by, self.admin)
        self.assertEqual(SystemSettings.objects.count(), 1)

    def test_bad_values_are_refused(self):
        self.client.force_login(self.admin)
        for data, error in (
            ({"low_attendance_percent": 0}, "greater than or equal to 1"),
            ({"low_attendance_percent": 101}, "less than or equal to 100"),
            ({"low_attendance_percent": 75, "semester_start": "2026-12-01"}, "Set both semester dates"),
            ({"low_attendance_percent": 75, "semester_start": "2026-12-01", "semester_end": "2026-11-01"},
             "must start on or before"),
        ):
            with self.subTest(data=data):
                self.assertContains(self.client.post(URL, data), error)
        self.assertEqual(get_system_settings().low_attendance_percent, 75)


class LimitInUseTests(SettingsTestData):
    def setUp(self):
        for session, status in zip(self.november, (P, P, L, A)):
            self.mark(session, status)

    def test_report_warning_follows_the_limit_straight_away(self):
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(reverse("reports:attendance")), "below 75% attendance")
        self.set_rules(percent=80)
        self.assertContains(self.client.get(reverse("reports:attendance")), "1 student row below 80% attendance")

    def test_alert_uses_the_limit(self):
        alerts = Notification.objects.filter(user=self.student, message__startswith="Low attendance")
        self.assertFalse(alerts.exists())  # 75% is not below 75%
        self.set_rules(percent=80)
        self.november[3].attendance.get(student=self.student).save()  # any saved mark re-runs the checks
        self.assertIn("(below 80%)", alerts.get().message)

    def test_my_attendance_and_charts_use_the_limit(self):
        self.set_rules(percent=80)
        self.client.force_login(self.student)
        page = self.client.get(reverse("attendance:my"))
        self.assertContains(page, "Below 80% is shown in red")
        self.assertContains(page, "bg-danger")
        self.client.force_login(self.admin)
        charts = self.client.get(reverse("reports:charts"))
        self.assertContains(charts, "Modules Below 80%")
        self.assertContains(charts, '<script id="low-attendance-percent" type="application/json">80</script>',
                            html=False)
        chart = self.client.get(reverse("reports:module-chart", args=[self.agile.pk]))
        self.assertContains(chart, '<script id="low-attendance-percent" type="application/json">80</script>',
                            html=False)


class SemesterTests(SettingsTestData):
    def setUp(self):
        self.mark(self.october, A)
        for session in self.november:
            self.mark(session, P)
        self.set_rules(start=date(2026, 11, 1), end=date(2027, 1, 31))

    def test_report_shows_the_semester_first_but_chosen_dates_win(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("reports:attendance"))
        self.assertContains(page, 'value="2026-11-01"')
        self.assertEqual(page.context["summary"]["classes"], 4)  # October left out
        chosen = self.client.get(reverse("reports:attendance"), {"date_from": "2026-10-01", "date_to": ""})
        self.assertEqual(chosen.context["summary"]["classes"], 5)

    def test_my_attendance_counts_only_this_semester(self):
        self.client.force_login(self.student)
        page = self.client.get(reverse("attendance:my"))
        self.assertEqual(page.context["module_cards"][0]["stats"]["percent"], 100.0)
        self.assertContains(page, "Showing the current semester: 1 Nov 2026 to 31 Jan 2027")
        detail = self.client.get(reverse("attendance:my-module", args=[self.agile.pk]))
        self.assertEqual(len(detail.context["records"]), 4)

    def test_charts_count_only_this_semester(self):
        self.client.force_login(self.admin)
        charts = self.client.get(reverse("reports:charts"))
        self.assertEqual(charts.context["summary"]["total_records"], 4)
        chart = self.client.get(reverse("reports:module-chart", args=[self.agile.pk]))
        self.assertEqual(chart.context["stats"]["classes_count"], 4)

    def test_alerts_ignore_classes_before_the_semester(self):
        # Without a semester the October absence would make it 80%; the limit is 85%.
        self.set_rules(percent=85, start=date(2026, 11, 1), end=date(2027, 1, 31))
        Notification.objects.all().delete()  # alerts from marking the classes in setUp
        self.november[0].attendance.get(student=self.student).save()
        self.assertFalse(Notification.objects.filter(
            user=self.student, message__startswith="Low attendance").exists())
        self.set_rules(percent=85)  # no semester: October counts again
        self.november[0].attendance.get(student=self.student).save()
        self.assertTrue(Notification.objects.filter(
            user=self.student, message__startswith="Low attendance").exists())
