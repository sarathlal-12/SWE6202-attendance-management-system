"""Tests for SCRUM-26 (class cancellation notice) and SCRUM-84 (absence email mock-up)."""
import re
from datetime import date, timedelta

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord
from attendance.views import module_percentages
from enrolments.models import Enrolment

from .emails import FOUR_WEEKS, TWO_DAYS, sample_emails
from .models import Notification


class CancelClassTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile")
        lecturer = {"role": User.Role.STAFF, "staff_level": User.StaffLevel.LECTURER}
        cls.priya = User.objects.create_user("priya", **lecturer)
        cls.james = User.objects.create_user("james", **lecturer)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.manager = User.objects.create_user(
            "omar", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER, course=course)
        cls.fatima = User.objects.create_user("fatima", first_name="Fatima", course=course, year=3)
        cls.rahul = User.objects.create_user("rahul", first_name="Rahul", course=course, year=3)
        cls.outsider = User.objects.create_user("lina", course=course, year=3)  # not enrolled
        for student in (cls.fatima, cls.rahul):
            Enrolment.objects.create(student=student, module=cls.module)
        cls.room = Room.objects.create(name="B-204")
        cls.next_week = timezone.localdate() + timedelta(days=7)

    def make_class(self, day=None, lecturer=None, start="09:00"):
        return ClassSession.objects.create(
            module=self.module, date=day or self.next_week, start_time=start, end_time="10:00",
            room=self.room, lecturer=lecturer or self.priya)

    def cancel(self, user, session, reason="Lecturer is ill"):
        self.client.force_login(user)
        return self.client.post(reverse("academics:class-cancel", args=[session.pk]), {"reason": reason})

    # ---- who can cancel -----------------------------------------------------------

    def test_lecturer_cancels_own_class_and_enrolled_students_are_notified(self):
        session = self.make_class()
        response = self.cancel(self.priya, session)
        self.assertRedirects(response, reverse("academics:staff-area"))
        session.refresh_from_db()
        self.assertTrue(session.cancelled)
        self.assertEqual(session.cancel_reason, "Lecturer is ill")
        notified = set(Notification.objects.values_list("user__username", flat=True))
        self.assertEqual(notified, {"fatima", "rahul"})  # not Lina, she is not enrolled
        note = self.fatima.notifications.get()
        self.assertIn("SWE6202", note.message)
        self.assertIn("Lecturer is ill", note.message)
        self.assertFalse(note.read)

    def test_admin_cancels_any_class(self):
        session = self.make_class(lecturer=self.james)
        self.assertRedirects(self.cancel(self.admin, session), reverse("academics:timetable"))
        session.refresh_from_db()
        self.assertTrue(session.cancelled)

    def test_lecturer_cannot_cancel_someone_elses_class(self):
        session = self.make_class(lecturer=self.james)
        self.assertEqual(self.cancel(self.priya, session).status_code, 404)
        session.refresh_from_db()
        self.assertFalse(session.cancelled)

    def test_students_and_other_staff_cannot_cancel(self):
        session = self.make_class()
        for user in (self.fatima, self.manager):
            with self.subTest(user=user.username):
                self.assertEqual(self.cancel(user, session).status_code, 403)
        self.assertFalse(Notification.objects.exists())

    def test_reason_is_required(self):
        session = self.make_class()
        page = self.cancel(self.priya, session, reason="")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "This field is required")
        session.refresh_from_db()
        self.assertFalse(session.cancelled)

    def test_cancelling_twice_does_not_notify_twice(self):
        session = self.make_class()
        self.cancel(self.priya, session)
        self.cancel(self.priya, session)
        self.assertEqual(Notification.objects.count(), 2)

    def test_cancel_page_and_links(self):
        session = self.make_class()
        self.client.force_login(self.priya)
        page = self.client.get(reverse("academics:class-cancel", args=[session.pk]))
        self.assertContains(page, "Every student enrolled in this class will get a notification")
        url = reverse("academics:class-cancel", args=[session.pk])
        self.assertContains(self.client.get(reverse("academics:staff-area")), url)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("academics:timetable")), url)

    def test_cancel_form_works_with_csrf_checks_on(self):
        """The real browser flow: the page's own form must carry a CSRF token (Zephyr TC43).

        The normal test client skips CSRF checks, so the other tests could not catch a missing token.
        """
        session = self.make_class()
        url = reverse("academics:class-cancel", args=[session.pk])
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.priya)
        page = browser.get(url).content.decode()
        # Only look inside the cancel form itself: the Log out form in the header has its own token.
        cancel_form = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if 'name="reason"' in f)
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', cancel_form)
        self.assertIsNotNone(token, "The cancel form has no CSRF token.")
        response = browser.post(url, {"reason": "Lecturer is ill", "csrfmiddlewaretoken": token.group(1)})
        self.assertRedirects(response, reverse("academics:staff-area"))
        session.refresh_from_db()
        self.assertTrue(session.cancelled)

    # ---- cancelled classes do not count --------------------------------------------

    def test_cancelled_class_does_not_count_in_attendance(self):
        held = self.make_class(day=date(2026, 11, 2))
        cancelled = self.make_class(day=date(2026, 11, 9))
        AttendanceRecord.objects.create(session=held, student=self.fatima, status="PRESENT")
        AttendanceRecord.objects.create(session=cancelled, student=self.fatima, status="ABSENT")
        self.assertEqual(module_percentages(self.module, [self.fatima])[self.fatima.pk], 50)
        self.cancel(self.priya, cancelled)
        self.assertEqual(module_percentages(self.module, [self.fatima])[self.fatima.pk], 100)
        self.client.force_login(self.admin)
        report = self.client.get(reverse("reports:attendance"))
        self.assertEqual(report.context["rows"][0]["percent"], 100)
        self.assertEqual(report.context["summary"]["classes"], 1)

    def test_cancelled_class_cannot_be_marked(self):
        past = self.make_class(day=timezone.localdate() - timedelta(days=1))
        self.cancel(self.priya, past)
        page = self.client.get(reverse("attendance:sheet", args=[past.pk]))
        self.assertContains(page, "This class was cancelled")
        self.assertFalse(page.context["can_mark"])
        response = self.client.post(reverse("attendance:sheet", args=[past.pk]),
                                    {f"status_{self.fatima.pk}": "ABSENT", f"status_{self.rahul.pk}": "ABSENT"})
        self.assertRedirects(response, reverse("attendance:sheet", args=[past.pk]))
        self.assertFalse(AttendanceRecord.objects.exists())

    # ---- students see their notifications -------------------------------------------

    def test_student_sees_notifications_on_home_and_inbox(self):
        self.cancel(self.priya, self.make_class())
        self.client.force_login(self.fatima)
        home = self.client.get(reverse("home"))
        self.assertContains(home, "Cancelled: SWE6202")
        self.assertContains(home, '<span class="badge text-bg-warning">1<span class="visually-hidden"> unread</span>')
        self.assertContains(self.client.get(reverse("notifications:inbox")), "Lecturer is ill")

    def test_mark_all_read(self):
        self.cancel(self.priya, self.make_class())
        self.client.force_login(self.fatima)
        self.assertRedirects(self.client.post(reverse("notifications:mark-all-read")),
                             reverse("notifications:inbox"))
        self.assertFalse(self.fatima.notifications.filter(read=False).exists())
        self.assertTrue(self.rahul.notifications.filter(read=False).exists())  # only her own

    def test_users_only_see_their_own_notifications(self):
        Notification.objects.create(user=self.rahul, message="Private to Rahul")
        self.client.force_login(self.fatima)
        self.assertNotContains(self.client.get(reverse("notifications:inbox")), "Private to Rahul")
        self.assertNotContains(self.client.get(reverse("home")), "Private to Rahul")


class EmailPreviewTests(TestCase):
    URL = reverse("notifications:email-preview")

    @classmethod
    def setUpTestData(cls):
        cls.lecturer = User.objects.create_user(
            "priya", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.student = User.objects.create_user("fatima")

    def test_both_designs_exist(self):
        two_days, four_weeks = sample_emails()
        self.assertEqual((two_days.kind, four_weeks.kind), (TWO_DAYS, FOUR_WEEKS))
        self.assertIn("2 days absent", two_days.subject)
        self.assertIn("Mon 7 Dec 2026", two_days.body)
        self.assertIn("more than 4 weeks", four_weeks.body)
        self.assertIn("Sample Student", four_weeks.body)

    def test_staff_and_admin_see_the_preview_and_nothing_is_sent(self):
        for user in (self.lecturer, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                page = self.client.get(self.URL)
                self.assertContains(page, "Nothing is sent")
                self.assertContains(page, "We missed you in class: 2 days absent")
                self.assertContains(page, "absent for more than 4 weeks")
        self.assertEqual(len(mail.outbox), 0)

    def test_students_cannot_open_the_preview(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.URL).status_code, 403)
