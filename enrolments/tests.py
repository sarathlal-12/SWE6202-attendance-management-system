from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse

from academics.models import Course, Division, Module
from accounts.models import User
from .models import Enrolment


class EnrolmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        division = Division.objects.create(name="BCS")
        cls.swe = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.cyb = Course.objects.create(division=division, code="CYB", name="Cyber Security")
        cls.agile = Module.objects.create(course=cls.swe, level=6, code="SWE6202", name="Agile Programming")
        cls.web = Module.objects.create(course=cls.swe, level=6, code="SWE6203", name="Web Development")
        cls.net = Module.objects.create(course=cls.cyb, level=5, code="CYB5101", name="Networks")
        cls.fatima = User.objects.create_user("fatima", first_name="Fatima", last_name="Ali",
                                              role=User.Role.STUDENT, course=cls.swe, year=3)
        cls.omar = User.objects.create_user("omar", first_name="Omar", last_name="Haddad",
                                            role=User.Role.STUDENT, course=cls.swe, year=3)

    def setUp(self):
        self.client.force_login(self.admin)

    def url(self, name, *args):
        return reverse("enrolments:" + name, args=args)

    def test_choose_modules_for_a_student(self):
        url = self.url("student-modules", self.fatima.pk)
        page = self.client.get(url)
        self.assertContains(page, "SWE6202")
        self.assertNotContains(page, "CYB5101")  # other course's module is not offered
        self.client.post(url, {"modules": [self.agile.pk, self.web.pk]})
        self.assertEqual(set(Module.objects.filter(enrolments__student=self.fatima)), {self.agile, self.web})
        # Unticking a module removes the student from it.
        self.client.post(url, {"modules": [self.agile.pk]})
        self.assertEqual(list(Module.objects.filter(enrolments__student=self.fatima)), [self.agile])
        # A module from another course is rejected.
        self.assertEqual(self.client.post(url, {"modules": [self.net.pk]}).status_code, 200)
        self.assertFalse(Enrolment.objects.filter(module=self.net).exists())

    def test_class_list_add_and_remove(self):
        url = self.url("module-students", self.agile.pk)
        self.client.post(url, {"students": [self.fatima.pk, self.omar.pk]})
        page = self.client.get(url)
        self.assertContains(page, "Fatima Ali")
        self.assertContains(page, "Omar Haddad")
        enrolment = Enrolment.objects.get(student=self.omar, module=self.agile)
        self.assertEqual(self.client.get(self.url("remove", enrolment.pk)).status_code, 405)
        response = self.client.post(self.url("remove", enrolment.pk), follow=True)
        self.assertContains(response, "Student removed from module.")
        self.assertNotContains(response, "<td>Omar Haddad</td>", html=True)
        self.assertTrue(Enrolment.objects.filter(student=self.fatima, module=self.agile).exists())

    def test_overview_search_and_counts(self):
        Enrolment.objects.create(student=self.fatima, module=self.agile)
        page = self.client.get(self.url("overview"))
        self.assertContains(page, "Fatima")
        self.assertContains(page, "Agile Programming")
        page = self.client.get(self.url("overview"), {"q": "omar"})
        self.assertContains(page, "Omar")
        self.assertNotContains(page, "Fatima")

    def test_rules_on_the_model(self):
        staff = User.objects.create_user("lect", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        with self.assertRaises(ValidationError):
            Enrolment(student=staff, module=self.agile).full_clean()
        with self.assertRaises(ValidationError):
            Enrolment(student=self.fatima, module=self.net).full_clean()
        Enrolment.objects.create(student=self.fatima, module=self.agile)
        with self.assertRaises(ValidationError):  # no duplicates
            Enrolment(student=self.fatima, module=self.agile).full_clean()
        with self.assertRaises(ProtectedError):  # a module with students cannot be deleted
            self.agile.delete()

    def test_student_without_course_is_sent_back(self):
        nocourse = User.objects.create_user("new", role=User.Role.STUDENT)
        response = self.client.get(self.url("student-modules", nocourse.pk), follow=True)
        self.assertContains(response, "Give this student a course and year first")

    def test_only_administrators_can_manage_enrolments(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url("overview")).status_code, 302)
        self.client.force_login(self.fatima)
        for url in [self.url("overview"), self.url("student-modules", self.fatima.pk),
                    self.url("module-students", self.agile.pk)]:
            self.assertEqual(self.client.get(url).status_code, 403)
