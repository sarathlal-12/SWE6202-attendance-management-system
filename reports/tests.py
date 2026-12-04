"""Tests for SCRUM-25: attendance reports per module, date range, class or student."""
from datetime import date

from django.test import TestCase
from django.urls import reverse

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord

P, A, L = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.ABSENT, AttendanceRecord.Status.LATE
URL = reverse("reports:attendance")


class ReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        bcs = Division.objects.create(name="BCS")
        biz = Division.objects.create(name="Business")
        cls.swe = Course.objects.create(division=bcs, code="SWE", name="Software Engineering")
        cls.cyb = Course.objects.create(division=bcs, code="CYB", name="Cyber Security")
        bba = Course.objects.create(division=biz, code="BBA", name="Business")
        cls.agile = Module.objects.create(course=cls.swe, level=6, code="SWE6202", name="Agile")
        cls.projects = Module.objects.create(course=cls.swe, level=6, code="SWE6203", name="Projects")
        cls.crypto = Module.objects.create(course=cls.cyb, level=6, code="CYB6001", name="Crypto")
        cls.market = Module.objects.create(course=bba, level=6, code="BBA6001", name="Marketing")

        lecturer = {"role": User.Role.STAFF, "staff_level": User.StaffLevel.LECTURER}
        cls.priya = User.objects.create_user("priya", **lecturer)
        cls.james = User.objects.create_user("james", **lecturer)
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.omar = User.objects.create_user(
            "omar", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER, course=cls.swe)
        cls.aisha = User.objects.create_user(
            "aisha", role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR, division=bcs)
        cls.fatima = User.objects.create_user(
            "fatima", first_name="Fatima", last_name="Ali", course=cls.swe, year=3, student_id="2400001")
        cls.rahul = User.objects.create_user("rahul", first_name="Rahul", last_name="Menon", course=cls.swe, year=3)
        cls.sam = User.objects.create_user("sam", first_name="Sam", last_name="Cole", course=cls.cyb, year=3)
        cls.lina = User.objects.create_user("lina", first_name="Lina", last_name="Haddad", course=bba, year=3)

        room = Room.objects.create(name="B-204")
        hour = iter(range(8, 20))

        def lesson(module, day, lecturer):
            h = next(hour)
            return ClassSession.objects.create(
                module=module, date=day, start_time=f"{h:02}:00", end_time=f"{h:02}:30",
                room=room, lecturer=lecturer)

        # Agile (Priya): Fatima P, L, A, A -> 50%. Rahul P, P, P, P -> 100%.
        cls.agile_classes = [lesson(cls.agile, date(2026, 11, d), cls.priya) for d in (2, 9, 16, 23)]
        for session, mark in zip(cls.agile_classes, (P, L, A, A)):
            AttendanceRecord.objects.create(session=session, student=cls.fatima, status=mark)
            AttendanceRecord.objects.create(session=session, student=cls.rahul, status=P)
        # Projects (James): Fatima present.
        cls.projects_class = lesson(cls.projects, date(2026, 11, 3), cls.james)
        AttendanceRecord.objects.create(session=cls.projects_class, student=cls.fatima, status=P)
        # Other course in the same division, and another division.
        AttendanceRecord.objects.create(
            session=lesson(cls.crypto, date(2026, 11, 4), cls.james), student=cls.sam, status=A)
        AttendanceRecord.objects.create(
            session=lesson(cls.market, date(2026, 11, 5), cls.james), student=cls.lina, status=P)

    def report(self, user, **choices):
        self.client.force_login(user)
        return self.client.get(URL, choices)

    def row_keys(self, response):
        return {(r["student"], r["module"]) for r in response.context["rows"]}

    # ---- numbers --------------------------------------------------------------

    def test_percentage_absences_and_lates(self):
        page = self.report(self.admin, module=self.agile.pk)
        fatima, rahul = page.context["rows"]  # lowest % first
        self.assertEqual((fatima["student"], fatima["student_id"]), ("Fatima Ali", "2400001"))
        self.assertEqual((fatima["total"], fatima["present"], fatima["late"], fatima["absent"]), (4, 1, 1, 2))
        self.assertEqual(fatima["percent"], 50)  # late counts as attended
        self.assertTrue(fatima["warning"])
        self.assertEqual(rahul["percent"], 100)
        self.assertFalse(rahul["warning"])
        summary = page.context["summary"]
        self.assertEqual((summary["classes"], summary["absent"], summary["late"]), (4, 2, 1))
        self.assertEqual(summary["percent"], 75)
        self.assertContains(page, "1 student row below 80% attendance")
        self.assertContains(page, "Late arrivals")

    def test_date_range(self):
        page = self.report(self.admin, module=self.agile.pk, date_from="2026-11-09", date_to="2026-11-16")
        fatima = page.context["rows"][0]
        self.assertEqual((fatima["total"], fatima["late"], fatima["absent"]), (2, 1, 1))

    def test_one_class(self):
        page = self.report(self.admin, session=self.agile_classes[3].pk)
        self.assertEqual(page.context["summary"]["classes"], 1)
        self.assertEqual({r["percent"] for r in page.context["rows"]}, {0, 100})

    def test_one_student_across_modules(self):
        page = self.report(self.admin, student=self.fatima.pk)
        self.assertEqual(self.row_keys(page), {("Fatima Ali", "SWE6202"), ("Fatima Ali", "SWE6203")})

    def test_dates_the_wrong_way_round(self):
        page = self.report(self.admin, date_from="2026-11-20", date_to="2026-11-01")
        self.assertContains(page, "must be on or before")
        self.assertNotIn("rows", page.context)

    def test_nothing_marked(self):
        page = self.report(self.admin, date_from="2027-01-01")
        self.assertContains(page, "No attendance has been marked")

    # ---- each level sees only its own area ---------------------------------------

    def test_admin_sees_everything(self):
        page = self.report(self.admin)
        self.assertEqual(len(page.context["rows"]), 5)

    def test_lecturer_sees_only_own_classes(self):
        page = self.report(self.priya)
        self.assertEqual({m for _, m in self.row_keys(page)}, {"SWE6202"})
        self.assertEqual(list(page.context["form"].fields["module"].queryset), [self.agile])

    def test_course_manager_sees_own_course(self):
        page = self.report(self.omar)
        self.assertEqual({m for _, m in self.row_keys(page)}, {"SWE6202", "SWE6203"})

    def test_coordinator_sees_own_division(self):
        page = self.report(self.aisha)
        self.assertEqual({m for _, m in self.row_keys(page)}, {"SWE6202", "SWE6203", "CYB6001"})

    def test_choices_from_another_area_are_refused(self):
        for choice in ({"module": self.market.pk}, {"session": self.projects_class.pk},
                       {"student": self.lina.pk}):
            with self.subTest(choice=choice):
                page = self.report(self.priya, **choice)
                self.assertContains(page, "Select a valid choice")
                self.assertNotIn("rows", page.context)

    def test_students_and_staff_without_an_area_are_forbidden(self):
        no_course = User.objects.create_user(
            "nocourse", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER)
        for user in (self.fatima, no_course):
            with self.subTest(user=user.username):
                self.assertEqual(self.report(user).status_code, 403)

    def test_logged_out_goes_to_login(self):
        response = self.client.get(URL)
        self.assertRedirects(response, f"{reverse('login')}?next={URL}")

    def test_menu_link_for_staff_and_admin(self):
        for user in (self.admin, self.priya, self.omar):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertContains(self.client.get(reverse("home")), f'href="{URL}">Reports</a>')
