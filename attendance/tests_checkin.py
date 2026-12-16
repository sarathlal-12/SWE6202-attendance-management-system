"""Tests for SCRUM-82: the student's "I'm Present" check-in and the lecturer's pending requests."""
import json
import re
from datetime import datetime, time, timedelta
from unittest import mock

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from enrolments.models import Enrolment

from .models import AttendanceChange, AttendanceRecord, CheckIn

P, A = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT
HTMX = {"HTTP_HX_REQUEST": "true"}


class CheckInTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile Programming")
        cls.other_module = Module.objects.create(course=course, level=6, code="SWE6203", name="Projects")
        staff = {"role": User.Role.STAFF, "staff_level": User.StaffLevel.LECTURER}
        cls.priya = User.objects.create_user("priya", first_name="Priya", last_name="Nair", **staff)
        cls.james = User.objects.create_user("james", **staff)
        cls.fatima = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=course, year=3, student_id="2400001")
        cls.rahul = User.objects.create_user("rahul", first_name="Rahul", last_name="Menon", course=course, year=3)
        for student in (cls.fatima, cls.rahul):
            Enrolment.objects.create(student=student, module=cls.module)
        cls.room = Room.objects.create(name="B-204")
        cls.today = timezone.localdate()
        # Runs all day, so it is always "running" while the tests run.
        cls.running = cls.make_class(cls.today, "00:00", "23:59:59")

    @classmethod
    def make_class(cls, day, start="09:00", end="11:00", **kwargs):
        fields = {"module": cls.module, "lecturer": cls.priya, "room": cls.room, **kwargs}
        return ClassSession.objects.create(date=day, start_time=start, end_time=end, **fields)

    def press(self, session=None, **kwargs):
        return self.client.post(reverse("attendance:check-in-class", args=[(session or self.running).pk]), **kwargs)

    def request_from(self, student):
        return CheckIn.objects.create(session=self.running, student=student)

    def decide(self, check_in, action, **kwargs):
        url = reverse("attendance:check-in-decide", args=[check_in.session_id, check_in.pk])
        return self.client.post(url, {"action": action}, **kwargs)


class StudentCheckInTests(CheckInTestData):
    def setUp(self):
        self.client.force_login(self.fatima)

    def test_button_shows_during_a_running_class(self):
        page = self.client.get(reverse("attendance:check-in"))
        self.assertContains(page, "I'm Present")
        self.assertContains(page, "Agile Programming")

    def test_pressing_sends_one_request(self):
        page = self.press(follow=True)
        self.assertContains(page, "Request sent.")
        self.assertContains(page, "Waiting for your lecturer")
        self.assertNotContains(page, ">I'm Present</button>", html=False)
        self.assertContains(self.press(follow=True), "You already sent a request")
        check_in = CheckIn.objects.get()
        self.assertEqual((check_in.student, check_in.status), (self.fatima, CheckIn.Status.PENDING))
        self.assertFalse(AttendanceRecord.objects.exists())  # not marked until the lecturer approves

    def test_no_button_outside_a_running_class(self):
        self.running.delete()
        page = self.client.get(reverse("attendance:check-in"))
        self.assertContains(page, "You have no class running right now.")
        for day, start, end in [(self.today - timedelta(days=1), "00:00", "23:59:59"),
                                (self.today + timedelta(days=1), "00:00", "23:59:59")]:
            session = self.make_class(day, start, end)
            with self.subTest(day=day):
                self.assertNotContains(self.client.get(reverse("attendance:check-in")), "Agile Programming")
                self.assertEqual(self.press(session).status_code, 404)
        self.assertFalse(CheckIn.objects.exists())

    def test_only_between_start_and_end_time(self):
        # "Now" is fixed at 12:00 today, so this test does not depend on the clock.
        noon = timezone.make_aware(datetime.combine(self.today, time(12)))
        self.running.delete()
        rooms = [Room.objects.create(name=f"Room {n}") for n in range(4)]
        later = self.make_class(self.today, "12:01", "14:00", room=rooms[0])
        ended = self.make_class(self.today, "10:00", "12:00", room=rooms[1], lecturer=self.james)
        just_started = self.make_class(self.today, "12:00", "13:00", room=rooms[2], module=self.other_module)
        Enrolment.objects.create(student=self.fatima, module=self.other_module)
        with mock.patch("attendance.checkin_views.timezone.localtime", return_value=noon):
            for session in (later, ended):
                with self.subTest(start=session.start_time):
                    self.assertEqual(self.press(session).status_code, 404)
            self.assertContains(self.client.get(reverse("attendance:check-in")), "Projects")
            self.assertEqual(self.press(just_started).status_code, 302)
        self.assertEqual(CheckIn.objects.get().session, just_started)

    def test_only_enrolled_students(self):
        not_mine = self.make_class(self.today, "00:00", "23:59:59", module=self.other_module,
                                   room=Room.objects.create(name="Lab 3"), lecturer=self.james)
        self.assertNotContains(self.client.get(reverse("attendance:check-in")), "Projects")
        self.assertEqual(self.press(not_mine).status_code, 404)
        self.assertFalse(CheckIn.objects.exists())

    def test_cancelled_class_has_no_button(self):
        ClassSession.objects.filter(pk=self.running.pk).update(cancelled=True)
        self.assertNotContains(self.client.get(reverse("attendance:check-in")), "Agile Programming")
        self.assertEqual(self.press().status_code, 404)

    def test_already_marked_student_sees_the_mark(self):
        AttendanceRecord.objects.create(session=self.running, student=self.fatima, status=A)
        page = self.client.get(reverse("attendance:check-in"))
        self.assertContains(page, "Marked Absent")
        self.assertNotContains(page, ">I'm Present</button>", html=False)
        self.assertContains(self.press(follow=True), "already marked")
        self.assertFalse(CheckIn.objects.exists())

    def test_page_keeps_checking_while_waiting(self):
        self.assertNotContains(self.client.get(reverse("attendance:check-in")), "every 5s")
        self.press()
        self.assertContains(self.client.get(reverse("attendance:check-in")), 'hx-trigger="every 5s"')
        part = self.client.get(reverse("attendance:check-in"), **HTMX)
        self.assertTemplateUsed(part, "attendance/checkin_list.html")
        self.assertTemplateNotUsed(part, "base.html")

    def test_declined_student_cannot_ask_again(self):
        check_in = self.request_from(self.fatima)
        check_in.status = CheckIn.Status.DECLINED
        check_in.save()
        self.assertContains(self.client.get(reverse("attendance:check-in")), "Declined")
        self.press()
        self.assertEqual(CheckIn.objects.get().status, CheckIn.Status.DECLINED)

    def test_only_students(self):
        for user in (self.priya, User.objects.create_user("admin", role=User.Role.ADMIN)):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(reverse("attendance:check-in")).status_code, 403)
                self.assertEqual(self.press().status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("attendance:check-in")).status_code, 302)

    def test_menu_link(self):
        self.assertContains(self.client.get(reverse("home")), f'href="{reverse("attendance:check-in")}"')


class LecturerCheckInTests(CheckInTestData):
    def setUp(self):
        self.client.force_login(self.priya)
        self.check_in = self.request_from(self.fatima)

    def sheet(self):
        return self.client.get(reverse("attendance:sheet", args=[self.running.pk]))

    def test_sheet_shows_pending_panel_with_counter_that_updates(self):
        page = self.sheet()
        self.assertContains(page, "Pending requests")
        self.assertContains(page, 'aria-label="1 pending"')
        self.assertContains(page, 'data-name="Fatima Ali"')
        self.assertContains(page, 'hx-trigger="every 5s"')
        self.assertContains(page, "checkin-toasts")  # the pop-up
        self.request_from(self.rahul)
        part = self.client.get(reverse("attendance:check-in-pending", args=[self.running.pk]), **HTMX)
        self.assertContains(part, 'aria-label="2 pending"')
        self.assertContains(part, "Rahul Menon")
        self.assertTemplateNotUsed(part, "base.html")

    def test_approve_works_with_csrf_checks_on(self):
        """The first sheet load must give the Approve form its own CSRF token, not rely on HTMX.

        The normal test client skips CSRF checks, so this turns them on (same check as PR #25).
        """
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.priya)
        page = browser.get(reverse("attendance:sheet", args=[self.running.pk])).content.decode()
        decide_url = reverse("attendance:check-in-decide", args=[self.running.pk, self.check_in.pk])
        approve_form = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if decide_url in f)
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', approve_form)
        self.assertIsNotNone(token, "The Approve form has no CSRF token.")
        response = browser.post(decide_url, {"action": "approve", "csrfmiddlewaretoken": token.group(1)})
        self.assertRedirects(response, reverse("attendance:sheet", args=[self.running.pk]))
        self.assertEqual(AttendanceRecord.objects.get(student=self.fatima).status, P)

    def test_approve_marks_present(self):
        response = self.decide(self.check_in, "approve", **HTMX)
        self.assertContains(response, "No pending requests.")
        self.assertEqual(json.loads(response["HX-Trigger"]), {"checkinApproved": {"student": self.fatima.pk}})
        self.assertEqual(AttendanceRecord.objects.get(student=self.fatima).status, P)
        self.check_in.refresh_from_db()
        self.assertEqual((self.check_in.status, self.check_in.decided_by), (CheckIn.Status.APPROVED, self.priya))
        self.assertIsNotNone(self.check_in.decided_at)
        # On reload the sheet shows Fatima as Present.
        self.assertEqual(self.sheet().context["form"][f"status_{self.fatima.pk}"].value(), P)

    def test_decline_leaves_the_student_unmarked(self):
        response = self.decide(self.check_in, "decline", **HTMX)
        self.assertFalse(response.has_header("HX-Trigger"))
        self.assertFalse(AttendanceRecord.objects.exists())
        self.check_in.refresh_from_db()
        self.assertEqual(self.check_in.status, CheckIn.Status.DECLINED)

    def test_lecturer_can_still_change_the_mark_by_hand(self):
        self.decide(self.check_in, "approve")
        sheet = reverse("attendance:sheet", args=[self.running.pk])
        data = {f"status_{self.fatima.pk}": A, f"status_{self.rahul.pk}": P, "reason": "left after ten minutes"}
        self.client.post(sheet, data)
        self.assertEqual(AttendanceRecord.objects.get(student=self.fatima).status, A)
        self.assertEqual(AttendanceChange.objects.get().reason, "left after ten minutes")

    def test_marking_the_rest_after_an_approval_needs_no_reason(self):
        self.decide(self.check_in, "approve")
        sheet = reverse("attendance:sheet", args=[self.running.pk])
        page = self.client.post(sheet, {f"status_{self.fatima.pk}": P, f"status_{self.rahul.pk}": A}, follow=True)
        self.assertContains(page, "Attendance saved.")
        self.assertEqual(AttendanceRecord.objects.get(student=self.rahul).status, A)

    def test_approving_a_hand_marked_student_is_kept_in_the_history(self):
        AttendanceRecord.objects.create(session=self.running, student=self.fatima, status=A, remark="no show")
        self.decide(self.check_in, "approve")
        record = AttendanceRecord.objects.get(student=self.fatima)
        self.assertEqual((record.status, record.remark), (P, "no show"))
        change = AttendanceChange.objects.get()
        self.assertEqual((change.old_status, change.new_status, change.changed_by), (A, P, self.priya))
        self.assertIn("I'm Present", change.reason)

    def test_answered_request_is_not_changed_again(self):
        self.decide(self.check_in, "decline")
        self.decide(self.check_in, "approve")
        self.check_in.refresh_from_db()
        self.assertEqual(self.check_in.status, CheckIn.Status.DECLINED)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_without_javascript_it_returns_to_the_sheet(self):
        page = self.decide(self.check_in, "approve", follow=True)
        self.assertRedirects(page, reverse("attendance:sheet", args=[self.running.pk]))
        self.assertContains(page, "Fatima Ali marked Present.")

    def test_bad_action_and_cancelled_class(self):
        self.assertEqual(self.decide(self.check_in, "delete").status_code, 400)
        ClassSession.objects.filter(pk=self.running.pk).update(cancelled=True)
        self.assertEqual(self.decide(self.check_in, "approve").status_code, 400)
        self.assertFalse(AttendanceRecord.objects.exists())
        self.assertEqual(CheckIn.objects.get().status, CheckIn.Status.PENDING)

    def test_only_the_class_lecturer(self):
        pending = reverse("attendance:check-in-pending", args=[self.running.pk])
        self.client.force_login(self.james)
        self.assertEqual(self.client.get(pending).status_code, 404)
        self.assertEqual(self.decide(self.check_in, "approve").status_code, 404)
        self.client.force_login(self.fatima)  # a student cannot approve their own request
        self.assertEqual(self.client.get(pending).status_code, 403)
        self.assertEqual(self.decide(self.check_in, "approve").status_code, 403)
        self.assertFalse(AttendanceRecord.objects.exists())

    def test_no_panel_on_a_class_that_has_not_started(self):
        tomorrow = self.make_class(self.today + timedelta(days=1))
        self.assertNotContains(self.client.get(reverse("attendance:sheet", args=[tomorrow.pk])), "Pending requests")
