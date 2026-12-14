"""Tests for the SCRUM-103 demo-data command."""
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from academics.models import ClassSession
from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

PASSWORD = "a-demo-pass-123"


def counts():
    return (User.objects.count(), ClassSession.objects.count(),
            AttendanceRecord.objects.count(), Enrolment.objects.count())


class SeedDemoTests(TestCase):
    def test_refuses_to_run_when_debug_is_off(self):
        with override_settings(DEBUG=False), self.assertRaisesMessage(CommandError, "only runs while developing"):
            call_command("seed_demo", password=PASSWORD, stdout=None)
        self.assertFalse(User.objects.filter(username__startswith="demo_").exists())

    @override_settings(DEBUG=True)
    def test_needs_a_password(self):
        with self.assertRaisesMessage(CommandError, "Choose a password"):
            call_command("seed_demo")

    @override_settings(DEBUG=True)
    def test_creates_demo_data_once(self):
        call_command("seed_demo", password=PASSWORD)
        first = counts()
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 13)
        self.assertTrue(User.objects.get(username="demo_student1").check_password(PASSWORD))
        self.assertGreater(AttendanceRecord.objects.count(), 0)
        call_command("seed_demo", password=PASSWORD)
        self.assertEqual(counts(), first)  # running again duplicates nothing

    @override_settings(DEBUG=True)
    def test_only_made_up_demo_records(self):
        call_command("seed_demo", password=PASSWORD)
        self.assertFalse(User.objects.exclude(username__startswith="demo_").exists())
        ids = User.objects.exclude(student_id=None).exclude(student_id="").values_list("student_id", flat=True)
        self.assertTrue(all(i.startswith("99000") for i in ids))
        self.assertFalse(ClassSession.objects.exclude(module__code__startswith="DEMO").exists())
