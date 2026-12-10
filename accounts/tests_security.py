"""Tests for SCRUM-18: keep student data safe."""
import os
import subprocess
import sys
from datetime import date

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord


def settings_with(**env):
    """Load config/settings.py in a fresh Python with these environment values; return its output."""
    code = ("import config.settings as s; "
            "print(s.DEBUG, getattr(s, 'SECURE_SSL_REDIRECT', False), "
            "getattr(s, 'SESSION_COOKIE_SECURE', False), getattr(s, 'CSRF_COOKIE_SECURE', False), "
            "getattr(s, 'SECURE_HSTS_SECONDS', 0))")
    return subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, capture_output=True,
                          text=True, env={**os.environ, **env})


class SecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile")
        cls.priya = User.objects.create_user(
            "priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        cls.fatima = User.objects.create_user("fatima", course=course, year=3)
        cls.rahul = User.objects.create_user("rahul", course=course, year=3)
        session = ClassSession.objects.create(
            module=module, date=date(2026, 11, 2), start_time="09:00", end_time="10:00",
            room=Room.objects.create(name="B-204"), lecturer=cls.priya)
        cls.session = session
        cls.record = AttendanceRecord.objects.create(session=session, student=cls.rahul, status="ABSENT")

    def test_passwords_are_hashed(self):
        user = User.objects.create_user("newstudent", password="Readable-Test-Value-1")
        user.refresh_from_db()
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertNotIn("Readable-Test-Value-1", user.password)
        self.assertTrue(user.check_password("Readable-Test-Value-1"))

    def test_students_cannot_see_other_students_records(self):
        self.client.force_login(self.fatima)
        for url in (reverse("attendance:sheet", args=[self.session.pk]),
                    reverse("attendance:correct", args=[self.record.pk]),
                    reverse("attendance:records"), reverse("attendance:changes"),
                    reverse("reports:attendance"), reverse("academics:timetable"),
                    reverse("accounts:user-list")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 403)
                self.assertNotContains(response, "rahul", status_code=403)

    def test_logged_out_visitors_are_sent_to_login(self):
        url = reverse("reports:attendance")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_secret_key_comes_from_the_environment(self):
        self.assertNotIn("SECRET_KEY = '", (settings.BASE_DIR / "config" / "settings.py").read_text())
        self.assertIn(".env", (settings.BASE_DIR / ".gitignore").read_text().splitlines())

    def test_https_settings_when_live(self):
        live = settings_with(DJANGO_DEBUG="0", DJANGO_HTTPS="1", DJANGO_SECRET_KEY="a-real-secret-for-the-test")
        self.assertEqual(live.stdout.split(), ["False", "True", "True", "True", "31536000"], live.stderr)
        dev = settings_with(DJANGO_DEBUG="1", DJANGO_HTTPS="0")
        self.assertEqual(dev.stdout.split(), ["True", "False", "False", "False", "0"], dev.stderr)

    def test_refuses_to_go_live_with_the_development_key(self):
        result = settings_with(DJANGO_DEBUG="0", DJANGO_SECRET_KEY="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Set DJANGO_SECRET_KEY", result.stderr)
