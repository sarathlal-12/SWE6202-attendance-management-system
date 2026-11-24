from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from .models import Course, Division, Module


class AcademicStructureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.division = Division.objects.create(name="BCS")
        cls.course = Course.objects.create(division=cls.division, code="SWE", name="Software Engineering")

    def setUp(self):
        self.client.force_login(self.admin)

    def url(self, name, *args):
        return reverse("academics:" + name, args=args)

    def test_module_creation_validation_and_search(self):
        data = {"course": self.course.pk, "level": 6, "code": "SWE6202", "name": "Agile Programming"}
        self.assertRedirects(self.client.post(self.url("module-add"), data), self.url("catalogue"))
        for q in ["agile", "6202", "6", "BCS", "Software Engineering"]:
            self.assertContains(self.client.get(self.url("catalogue"), {"q": q}), "Agile Programming")
        self.assertNotContains(self.client.get(self.url("catalogue"), {"q": "finance"}), "Agile Programming")
        self.assertEqual(self.client.post(self.url("module-add"), data).status_code, 200)
        data.update(code="BAD", level=0)
        self.assertEqual(self.client.post(self.url("module-add"), data).status_code, 200)
        self.assertEqual(Module.objects.count(), 1)

    def test_division_and_course_lifecycle(self):
        self.client.post(self.url("division-add"), {"name": "Arts"})
        division = Division.objects.get(name="Arts")
        self.client.post(self.url("division-edit", division.pk), {"name": "Art and Design"})
        division.refresh_from_db()
        self.assertEqual(division.name, "Art and Design")
        data = {"name": "Design", "code": "DES", "division": division.pk}
        self.client.post(self.url("course-add"), data)
        course = Course.objects.get(code="DES")
        self.client.post(self.url("course-edit", course.pk), {**data, "name": "Graphic Design"})
        course.refresh_from_db()
        self.assertEqual(course.name, "Graphic Design")
        self.client.post(self.url("division-remove", division.pk))
        self.assertTrue(Division.objects.filter(pk=division.pk).exists())
        self.assertContains(self.client.get(self.url("course-remove", course.pk)), "Graphic Design")
        self.client.post(self.url("course-remove", course.pk))
        self.client.post(self.url("division-remove", division.pk))
        self.assertFalse(Division.objects.filter(pk=division.pk).exists())

    def test_course_with_module_is_protected(self):
        Module.objects.create(course=self.course, level=6, code="SWE6202", name="Agile Programming")
        response = self.client.post(self.url("course-remove", self.course.pk), follow=True)
        self.assertContains(response, "still in use")
        self.assertTrue(Course.objects.filter(pk=self.course.pk).exists())

    def test_only_administrators_can_manage_academics(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url("catalogue")).status_code, 302)
        for role in [User.Role.STUDENT, User.Role.STAFF]:
            user = User.objects.create_user(role.lower(), role=role)
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url("catalogue")).status_code, 403)
            self.assertEqual(self.client.post(self.url("division-add"), {"name": "Blocked"}).status_code, 403)
            self.assertEqual(self.client.post(self.url("course-remove", self.course.pk)).status_code, 403)
        self.assertFalse(Division.objects.filter(name="Blocked").exists())
