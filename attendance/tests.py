from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from enrolments.models import Enrolment

from .models import AttendanceRecord

P, A, L = "PRESENT", "ABSENT", "LATE"


class AttendanceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile Programming")
        cls.other_module = Module.objects.create(course=course, level=6, code="SWE6203", name="Projects")
        staff = {"role": User.Role.STAFF, "staff_level": User.StaffLevel.LECTURER}
        cls.priya = User.objects.create_user("priya", first_name="Priya", last_name="Nair", **staff)
        cls.james = User.objects.create_user("james", **staff)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.fatima = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=course, year=3, student_id="2400001")
        cls.rahul = User.objects.create_user(
            "rahul", first_name="Rahul", last_name="Menon", course=course, year=3)
        for student in (cls.fatima, cls.rahul):
            Enrolment.objects.create(student=student, module=cls.module)
        cls.room = Room.objects.create(name="B-204")
        cls.today = timezone.localdate()
        cls.yesterday = cls.make_class(cls.today - timedelta(days=1))
        cls.last_week = cls.make_class(cls.today - timedelta(days=7))
        cls.tomorrow = cls.make_class(cls.today + timedelta(days=1))

    @classmethod
    def make_class(cls, day, start="09:00", end="11:00", **kwargs):
        defaults = {"module": cls.module, "lecturer": cls.priya, "room": cls.room}
        session = ClassSession.objects.create(
            date=day, start_time=start, end_time=end, **{**defaults, **kwargs})
        session.refresh_from_db()
        return session

    def setUp(self):
        self.client.force_login(self.priya)

    def url(self, session):
        return reverse("attendance:sheet", args=[session.pk])

    def mark(self, session, fatima=P, rahul=P, remark="", reason=None, **kwargs):
        data = {f"status_{self.fatima.pk}": fatima, f"remark_{self.fatima.pk}": remark,
                f"status_{self.rahul.pk}": rahul, "reason": reason}
        return self.client.post(self.url(session), {k: v for k, v in data.items() if v is not None}, **kwargs)

    def test_opens_on_today_and_can_pick_another_date(self):
        page = self.client.get(reverse("attendance:today"))
        self.assertContains(page, f'value="{self.today:%Y-%m-%d}"')
        self.assertContains(page, "You have no classes on")
        # A class starting at midnight today has always started.
        session = self.make_class(self.today, start="00:00", end="23:59")
        self.assertEqual(self.client.get(reverse("attendance:today")).context["session"], session)
        page = self.client.get(reverse("attendance:today"), {"date": self.yesterday.date.isoformat()})
        self.assertEqual(page.context["session"], self.yesterday)
        for bad in ("nonsense", "2026-02-30"):
            page = self.client.get(reverse("attendance:today"), {"date": bad})
            self.assertEqual(page.context["day"], self.today)

    def test_two_classes_on_one_day_can_both_be_opened(self):
        second = self.make_class(self.yesterday.date, start="12:00", end="13:00", module=self.other_module)
        page = self.client.get(self.url(self.yesterday))
        self.assertContains(page, self.url(second))
        self.assertContains(page, self.url(self.yesterday))

    def test_row_shows_date_name_id_buttons_and_remarks(self):
        page = self.client.get(self.url(self.yesterday))
        for text in ("Fatima Ali", "2400001", "Not set", "Present", "Absent", "Late",
                     f'name="remark_{self.fatima.pk}"', f"{self.yesterday.date:%d %b %Y}"):
            self.assertContains(page, text)

    def test_save_with_remark(self):
        page = self.mark(self.yesterday, L, A, remark="told me in advance", follow=True)
        self.assertContains(page, "Attendance saved.")
        record = AttendanceRecord.objects.get(student=self.fatima)
        self.assertEqual((record.status, record.remark), (L, "told me in advance"))
        self.assertContains(page, "told me in advance")

    def test_marking_again_changes_the_same_records(self):
        self.mark(self.yesterday, P, P)
        self.assertContains(self.client.get(self.url(self.yesterday)), "already marked")
        self.mark(self.yesterday, A, P, reason="marked by mistake")  # SCRUM-17: a change needs a reason
        self.assertEqual(AttendanceRecord.objects.count(), 2)
        self.assertEqual(AttendanceRecord.objects.get(student=self.fatima).status, A)
        # The database refuses a second record too.
        with self.assertRaises(IntegrityError), transaction.atomic():
            AttendanceRecord.objects.create(session=self.yesterday, student=self.fatima, status=P)

    def test_everyone_must_be_marked(self):
        page = self.mark(self.yesterday, P, None, remark="keep me")
        self.assertContains(page, "Choose Present, Absent or Late.")
        self.assertContains(page, "Nothing was saved.")
        self.assertContains(page, "keep me")  # what was typed is not lost
        self.assertFalse(AttendanceRecord.objects.exists())
        self.assertEqual(self.mark(self.yesterday, "WRONG", P).status_code, 200)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_percentages_and_average(self):
        self.assertIsNone(self.client.get(self.url(self.yesterday)).context["average"])
        self.mark(self.last_week, L, A)
        self.mark(self.yesterday, P, P)
        # Marks in another module do not count here.
        other = self.make_class(self.last_week.date, start="12:00", end="13:00", module=self.other_module)
        AttendanceRecord.objects.create(session=other, student=self.fatima, status=A)
        page = self.client.get(self.url(self.yesterday))
        # Late counts as attended: Fatima 2 of 2, Rahul 1 of 2, average 75%.
        self.assertEqual([row["percentage"] for row in page.context["rows"]], [100, 50])
        self.assertEqual(page.context["average"], 75)
        self.assertContains(page, "75%")

    def test_future_class_can_be_seen_but_not_marked(self):
        page = self.client.get(self.url(self.tomorrow))
        self.assertContains(page, "has not started yet")
        self.assertNotContains(page, "Save attendance")
        self.mark(self.tomorrow)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_only_own_classes(self):
        self.client.force_login(self.james)
        self.assertEqual(self.client.get(self.url(self.yesterday)).status_code, 404)
        self.assertEqual(self.mark(self.yesterday).status_code, 404)
        for user in (self.admin, self.fatima):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("attendance:today")).status_code, 403)
            self.assertEqual(self.mark(self.yesterday).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("attendance:today")).status_code, 302)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_post_without_a_class_saves_nothing(self):
        self.make_class(self.today, start="00:00", end="23:59")
        self.client.post(reverse("attendance:today"), {f"status_{self.fatima.pk}": P, f"status_{self.rahul.pk}": P})
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_marked_class_cannot_be_removed_from_the_timetable(self):
        self.mark(self.yesterday)
        self.client.force_login(self.admin)
        page = self.client.post(reverse("academics:class-remove", args=[self.yesterday.pk]), follow=True)
        self.assertContains(page, "already has attendance records")
        self.assertTrue(ClassSession.objects.filter(pk=self.yesterday.pk).exists())

    def test_menu_link(self):
        self.assertContains(self.client.get(reverse("home")), reverse("attendance:today"))


class StudentIdTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)

    def add(self, username, student_id, **extra):
        self.client.force_login(self.admin)
        data = {"username": username, "role": "STUDENT", "course": self.course.pk, "year": 3,
                "student_id": student_id, "password1": "Test-pass-12345", "password2": "Test-pass-12345"}
        return self.client.post(reverse("accounts:user-add"), {**data, **extra})

    def test_seven_digits_and_unique(self):
        self.assertEqual(self.add("one", "2400001").status_code, 302)
        for bad in ("240000", "24000011", "24A0001", "2400001"):
            self.assertEqual(self.add("two", bad).status_code, 200, bad)
        self.assertFalse(User.objects.filter(username="two").exists())

    def test_may_be_empty_for_many_students(self):
        self.assertEqual(self.add("one", "").status_code, 302)
        self.assertEqual(self.add("two", "").status_code, 302)
        self.assertIsNone(User.objects.get(username="two").student_id)

    def test_only_students_have_one(self):
        page = self.add("boss", "2400002", role="ADMIN", course="", year="")
        self.assertContains(page, "Only students have a student ID.")
