from datetime import date, time

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from enrolments.models import Enrolment

from .models import ClassSession, Course, Division, Module, Room


class StaffAreaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        division = Division.objects.create(name="Computing")
        other_division = Division.objects.create(name="Engineering")
        first_course = Course.objects.create(code="SWE", name="Software", division=division)
        second_course = Course.objects.create(code="NET", name="Networks", division=division)
        outside_course = Course.objects.create(code="CIV", name="Civil", division=other_division)
        cls.first = Module.objects.create(course=first_course, level=4, code="SWE401", name="Python")
        cls.second = Module.objects.create(course=second_course, level=6, code="NET601", name="Networks")
        cls.unassigned = Module.objects.create(course=first_course, level=5, code="SWE501", name="Algorithms")
        cls.outside = Module.objects.create(course=outside_course, level=5, code="CIV501", name="Surveying")
        cls.lecturer = User.objects.create_user(
            "PythonLecturer", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        other_lecturer = User.objects.create_user(
            "SurveyLecturer", role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.manager = User.objects.create_user(
            "SoftwareManager", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER,
            course=first_course,
        )
        User.objects.create_user(
            "NetworksManager", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER,
            course=second_course,
        )
        User.objects.create_user(
            "CivilManager", role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER,
            course=outside_course,
        )
        cls.coordinator = User.objects.create_user(
            "ComputingCoordinator", role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR,
            division=division,
        )
        cls.student = User.objects.create_user("OnlyPythonStudent", course=first_course, year=4)
        other_student = User.objects.create_user("OnlySurveyStudent", course=outside_course, year=5)
        Enrolment.objects.create(student=cls.student, module=cls.first)
        Enrolment.objects.create(student=other_student, module=cls.outside)
        cls.admin = User.objects.create_user("AdminUser", role=User.Role.ADMIN)
        room = Room.objects.create(name="Lab 1")
        schedule = {"room": room, "start_time": time(9), "end_time": time(10)}
        cls.own_class = ClassSession.objects.create(
            module=cls.first, lecturer=cls.lecturer, date=date(2026, 12, 1), **schedule,
        )
        ClassSession.objects.create(
            module=cls.first, lecturer=cls.lecturer, date=date(2026, 12, 2), **schedule,
        )
        ClassSession.objects.create(
            module=cls.second, lecturer=cls.lecturer, date=date(2026, 12, 3), **schedule,
        )
        cls.outside_class = ClassSession.objects.create(
            module=cls.outside, lecturer=other_lecturer, date=date(2026, 12, 4), **schedule,
        )

    def test_lecturer_sees_own_classes_across_courses_and_levels(self):
        self.client.force_login(self.lecturer)
        response = self.client.get(reverse("academics:staff-area"))
        self.assertContains(response, self.first.code)
        self.assertContains(response, self.second.code)
        self.assertNotContains(response, self.unassigned.code)
        self.assertNotContains(response, self.outside.code)
        self.assertEqual(len(response.context["classes"]), 3)
        self.assertEqual(len(response.context["modules"]), 2)

    def test_lecturer_roster_is_limited_to_their_class_and_its_module(self):
        self.client.force_login(self.lecturer)
        own = reverse("academics:staff-class-students", args=[self.own_class.pk])
        outside = reverse("academics:staff-class-students", args=[self.outside_class.pk])
        response = self.client.get(own)
        self.assertContains(response, "OnlyPythonStudent")
        self.assertNotContains(response, "OnlySurveyStudent")
        self.assertEqual(self.client.get(outside).status_code, 404)

    def test_student_who_changed_course_is_hidden_from_old_roster(self):
        self.student.course = self.outside.course
        self.student.save(update_fields=["course"])
        self.assertTrue(Enrolment.objects.filter(student=self.student, module=self.first).exists())

        self.client.force_login(self.lecturer)
        url = reverse("academics:staff-class-students", args=[self.own_class.pk])
        self.assertNotContains(self.client.get(url), self.student.username)

    def test_manager_sees_all_modules_in_assigned_course_and_their_lecturers(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("academics:staff-area"))
        self.assertContains(response, self.first.code)
        self.assertContains(response, self.unassigned.code)
        self.assertContains(response, "PythonLecturer", count=1)
        self.assertNotContains(response, self.second.code)
        self.assertNotContains(response, self.outside.code)
        spoofed_url = reverse("academics:staff-area") + f"?course={self.outside.course_id}"
        self.assertNotContains(self.client.get(spoofed_url), self.outside.code)

    def test_coordinator_sees_their_whole_division(self):
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("academics:staff-area"))
        for text in ("SoftwareManager", "NetworksManager", "PythonLecturer",
                     self.first.code, self.second.code, self.unassigned.code):
            self.assertContains(response, text)
        for text in ("CivilManager", "SurveyLecturer", self.outside.code):
            self.assertNotContains(response, text)

    def test_staff_routes_reject_roles_without_the_right_assignment(self):
        area = reverse("academics:staff-area")
        roster = reverse("academics:staff-class-students", args=[self.own_class.pk])
        self.assertEqual(self.client.get(area).status_code, 302)
        self.assertEqual(self.client.get(roster).status_code, 302)
        for user in (self.student, self.admin):
            self.client.force_login(user)
            self.assertEqual(self.client.get(area).status_code, 403)
            self.assertEqual(self.client.get(roster).status_code, 403)
        for user in (self.manager, self.coordinator):
            self.client.force_login(user)
            self.assertEqual(self.client.get(roster).status_code, 403)
        self.manager.course = None
        self.manager.save(update_fields=["course"])
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(area).status_code, 403)

    def test_coordinator_can_assign_and_replace_a_lecturer_without_a_class(self):
        url = reverse("academics:assign-lecturer", args=[self.unassigned.pk])
        area = reverse("academics:staff-area")
        self.client.force_login(self.coordinator)
        self.assertContains(self.client.get(url), 'name="lecturer"')
        self.assertRedirects(self.client.post(url, {"lecturer": self.lecturer.pk}), area)
        self.client.force_login(self.lecturer)
        self.assertContains(self.client.get(area), self.unassigned.code)

        replacement = self.outside_class.lecturer
        self.client.force_login(self.coordinator)
        self.assertRedirects(self.client.post(url, {"lecturer": replacement.pk}), area)
        self.client.force_login(replacement)
        self.assertContains(self.client.get(area), self.unassigned.code)
        self.client.force_login(self.lecturer)
        self.assertNotContains(self.client.get(area), self.unassigned.code)

    def test_coordinator_cannot_assign_outside_division(self):
        self.client.force_login(self.coordinator)
        url = reverse("academics:assign-lecturer", args=[self.outside.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"lecturer": self.lecturer.pk}).status_code, 404)
        self.outside.refresh_from_db()
        self.assertIsNone(self.outside.assigned_lecturer_id)

    def test_assignment_requires_coordinator_and_valid_lecturer(self):
        url = reverse("academics:assign-lecturer", args=[self.unassigned.pk])
        self.client.force_login(self.manager)
        self.assertEqual(self.client.post(url, {"lecturer": self.lecturer.pk}).status_code, 403)
        self.client.force_login(self.coordinator)
        response = self.client.post(url, {"lecturer": self.manager.pk})
        self.assertFormError(response.context["form"], "lecturer",
                             "Select a valid choice. That choice is not one of the available choices.")
        self.unassigned.refresh_from_db()
        self.assertIsNone(self.unassigned.assigned_lecturer_id)
