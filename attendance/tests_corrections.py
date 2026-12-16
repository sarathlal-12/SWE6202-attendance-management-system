"""Tests for SCRUM-17: correcting a saved mark with a reason, and the history of changes."""
from datetime import timedelta

from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from enrolments.models import Enrolment

from .models import AttendanceChange, AttendanceRecord

P, A, L = "PRESENT", "ABSENT", "LATE"


class CorrectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        course = Course.objects.create(
            division=Division.objects.create(name="BCS"), code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile Programming")
        staff = {"role": User.Role.STAFF, "staff_level": User.StaffLevel.LECTURER}
        cls.priya = User.objects.create_user("priya", first_name="Priya", last_name="Nair", **staff)
        cls.james = User.objects.create_user("james", first_name="James", last_name="Reid", **staff)
        cls.admin = User.objects.create_user("admin", first_name="Amal", last_name="Admin", role=User.Role.ADMIN)
        cls.fatima = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=course, year=3, student_id="2400001")
        cls.rahul = User.objects.create_user("rahul", first_name="Rahul", last_name="Menon", course=course, year=3)
        for student in (cls.fatima, cls.rahul):
            Enrolment.objects.create(student=student, module=cls.module)
        cls.session = ClassSession.objects.create(
            module=cls.module, lecturer=cls.priya, room=Room.objects.create(name="B-204"),
            date=timezone.localdate() - timedelta(days=1), start_time="09:00", end_time="11:00")

    def setUp(self):
        self.fatima_mark = AttendanceRecord.objects.create(session=self.session, student=self.fatima, status=A)
        self.rahul_mark = AttendanceRecord.objects.create(session=self.session, student=self.rahul, status=P)
        self.client.force_login(self.priya)

    def save_sheet(self, fatima=A, rahul=P, fatima_remark="", reason="", **kwargs):
        return self.client.post(reverse("attendance:sheet", args=[self.session.pk]), {
            f"status_{self.fatima.pk}": fatima, f"remark_{self.fatima.pk}": fatima_remark,
            f"status_{self.rahul.pk}": rahul, f"remark_{self.rahul.pk}": "", "reason": reason,
        }, **kwargs)

    def correct(self, record, status, reason, remark="", **kwargs):
        return self.client.post(reverse("attendance:correct", args=[record.pk]),
                                {"status": status, "remark": remark, "reason": reason}, **kwargs)


class SheetCorrectionTests(CorrectionTests):
    def test_changing_a_saved_mark_needs_a_reason(self):
        page = self.save_sheet(fatima=P)
        self.assertContains(page, "Give a reason for changing saved marks.")
        self.assertContains(page, "Nothing was saved.")
        self.fatima_mark.refresh_from_db()
        self.assertEqual(self.fatima_mark.status, A)
        self.assertFalse(AttendanceChange.objects.exists())

    def test_change_with_a_reason_is_saved_with_history(self):
        page = self.save_sheet(fatima=L, reason="Arrived late, marked absent by mistake", follow=True)
        self.assertContains(page, "Attendance saved. 1 saved mark corrected.")
        self.fatima_mark.refresh_from_db()
        self.assertEqual(self.fatima_mark.status, L)
        change = AttendanceChange.objects.get()
        self.assertEqual(
            (change.record, change.old_status, change.new_status, change.changed_by, change.reason),
            (self.fatima_mark, A, L, self.priya, "Arrived late, marked absent by mistake"))
        self.assertLess(timezone.now() - change.changed_at, timedelta(minutes=1))
        # The lecturer sees the history under the sheet.
        self.assertContains(page, "Changes to this class")
        self.assertContains(page, "Absent → <strong>Late</strong>", html=False)

    def test_a_remark_change_also_needs_a_reason_and_is_recorded(self):
        self.assertContains(self.save_sheet(fatima_remark="doctor's note"), "Give a reason")
        self.save_sheet(fatima_remark="doctor's note", reason="note received")
        change = AttendanceChange.objects.get()
        self.assertEqual((change.old_remark, change.new_remark, change.old_status, change.new_status),
                         ("", "doctor's note", A, A))

    def test_saving_without_changes_needs_no_reason_and_adds_no_history(self):
        page = self.save_sheet(follow=True)
        self.assertContains(page, "Attendance saved.")
        self.assertNotContains(page, "corrected")
        self.assertFalse(AttendanceChange.objects.exists())

    def test_only_changed_marks_get_history(self):
        self.save_sheet(fatima=P, rahul=A, reason="swapped by mistake")
        self.assertEqual(AttendanceChange.objects.count(), 2)
        self.save_sheet(fatima=P, rahul=P, reason="Rahul was here")
        self.assertEqual(AttendanceChange.objects.count(), 3)
        self.assertEqual(AttendanceChange.objects.first().record, self.rahul_mark)  # newest first

    def test_first_marking_needs_no_reason(self):
        AttendanceRecord.objects.all().delete()
        page = self.client.get(reverse("attendance:sheet", args=[self.session.pk]))
        self.assertNotContains(page, "Reason for changes")
        self.save_sheet()
        self.assertEqual(AttendanceRecord.objects.count(), 2)
        self.assertFalse(AttendanceChange.objects.exists())

    def test_sheet_shows_the_reason_box_once_marked(self):
        page = self.client.get(reverse("attendance:sheet", args=[self.session.pk]))
        self.assertContains(page, "Reason for changes")
        self.assertContains(page, "give a reason below")


class CorrectPageTests(CorrectionTests):
    def test_admin_corrects_any_mark(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse("attendance:correct", args=[self.fatima_mark.pk]))
        self.assertContains(page, "Fatima Ali")
        self.assertContains(page, "Saved mark: <strong>Absent</strong>", html=False)
        response = self.correct(self.fatima_mark, P, "medical certificate", remark="doctor's note")
        self.assertRedirects(response, reverse("attendance:changes"))
        self.fatima_mark.refresh_from_db()
        self.assertEqual((self.fatima_mark.status, self.fatima_mark.remark), (P, "doctor's note"))
        change = AttendanceChange.objects.get()
        self.assertEqual((change.changed_by, change.old_status, change.new_status), (self.admin, A, P))

    def test_reason_is_required(self):
        self.client.force_login(self.admin)
        page = self.correct(self.fatima_mark, P, "")
        self.assertContains(page, "This field is required.")
        self.assertContains(page, "Saved mark: <strong>Absent</strong>", html=False)  # not the typed value
        self.fatima_mark.refresh_from_db()
        self.assertEqual(self.fatima_mark.status, A)
        self.assertFalse(AttendanceChange.objects.exists())

    def test_nothing_changed_is_refused(self):
        self.client.force_login(self.admin)
        self.assertContains(self.correct(self.fatima_mark, A, "just because"), "Nothing was changed.")
        self.assertFalse(AttendanceChange.objects.exists())

    def test_own_lecturer_can_correct_and_returns_to_the_sheet(self):
        response = self.correct(self.fatima_mark, L, "came late")
        self.assertRedirects(response, reverse("attendance:sheet", args=[self.session.pk]))
        self.assertEqual(AttendanceChange.objects.get().changed_by, self.priya)

    def test_others_cannot_correct(self):
        for user in (self.james, self.fatima):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(reverse("attendance:correct", args=[self.fatima_mark.pk])).status_code, 403)
                self.assertEqual(self.correct(self.fatima_mark, P, "please").status_code, 403)
        self.fatima_mark.refresh_from_db()
        self.assertEqual(self.fatima_mark.status, A)
        self.assertFalse(AttendanceChange.objects.exists())

    def test_history_shows_on_the_correct_page(self):
        self.correct(self.fatima_mark, L, "came late")
        self.correct(self.fatima_mark, P, "was on time after all")
        page = self.client.get(reverse("attendance:correct", args=[self.fatima_mark.pk]))
        self.assertContains(page, "came late")
        self.assertContains(page, "was on time after all")
        self.assertEqual(list(page.context["changes"].values_list("new_status", flat=True)), [P, L])


class AdminChangesTests(CorrectionTests):
    def setUp(self):
        super().setUp()
        self.correct(self.fatima_mark, L, "came late")  # by Priya
        self.client.force_login(self.admin)

    def test_admin_sees_all_changes(self):
        self.correct(self.rahul_mark, A, "left early")
        page = self.client.get(reverse("attendance:changes"))
        for text in ("Fatima Ali", "Rahul Menon", "came late", "left early", "Priya Nair", "Amal Admin", "SWE6202"):
            self.assertContains(page, text)

    def test_search_changes(self):
        self.correct(self.rahul_mark, A, "left early")
        for q in ("Fatima", "2400001", "Priya", "came late"):
            with self.subTest(q=q):
                page = self.client.get(reverse("attendance:changes"), {"q": q})
                self.assertContains(page, "came late")
                self.assertNotContains(page, "left early")

    def test_find_a_mark_to_correct(self):
        page = self.client.get(reverse("attendance:records"), {"q": "2400001"})
        self.assertContains(page, reverse("attendance:correct", args=[self.fatima_mark.pk]))
        self.assertNotContains(page, reverse("attendance:correct", args=[self.rahul_mark.pk]))

    def test_find_a_mark_by_full_name(self):
        # TC31: a full name used to find nothing, because each field was checked against the whole text.
        for q in ("Fatima Ali", "  fatima   ali ", "Ali Fatima"):
            with self.subTest(q=q):
                page = self.client.get(reverse("attendance:records"), {"q": q})
                self.assertContains(page, reverse("attendance:correct", args=[self.fatima_mark.pk]))
                self.assertNotContains(page, reverse("attendance:correct", args=[self.rahul_mark.pk]))
        # Every word must match: a first name with someone else's last name finds nobody.
        page = self.client.get(reverse("attendance:records"), {"q": "Fatima Menon"})
        self.assertNotContains(page, reverse("attendance:correct", args=[self.fatima_mark.pk]))
        self.assertNotContains(page, reverse("attendance:correct", args=[self.rahul_mark.pk]))

    def test_search_changes_by_full_name(self):
        self.correct(self.rahul_mark, A, "left early")
        for q in ("Fatima Ali", "Priya Nair"):
            with self.subTest(q=q):
                page = self.client.get(reverse("attendance:changes"), {"q": q})
                self.assertContains(page, "came late")
                self.assertNotContains(page, "left early")

    def test_only_admins_see_these_pages(self):
        for user in (self.priya, self.fatima):
            self.client.force_login(user)
            for name in ("changes", "records"):
                with self.subTest(user=user.username, page=name):
                    self.assertEqual(self.client.get(reverse(f"attendance:{name}")).status_code, 403)

    def test_admin_menu_link(self):
        self.assertContains(self.client.get(reverse("home")), f'href="{reverse("attendance:changes")}"')
        self.client.force_login(self.priya)
        self.assertNotContains(self.client.get(reverse("home")), reverse("attendance:changes"))

    def test_history_cannot_be_lost(self):
        with self.assertRaises(ProtectedError):
            self.fatima_mark.delete()

    def test_django_admin_cannot_change_marks(self):
        superuser = User.objects.create_superuser("root", role=User.Role.ADMIN)
        self.client.force_login(superuser)
        url = reverse("admin:attendance_attendancerecord_change", args=[self.fatima_mark.pk])
        self.client.post(url, {"session": self.session.pk, "student": self.fatima.pk, "status": P})
        self.fatima_mark.refresh_from_db()
        self.assertEqual(self.fatima_mark.status, L)
