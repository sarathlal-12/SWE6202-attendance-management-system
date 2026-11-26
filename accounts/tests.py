from academics.models import Course, Division
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.urls import reverse

User = get_user_model()
PASSWORD = 'a-strong-pass-123'


class ProjectSetupTests(TestCase):
    """SCRUM-28: the project runs on MySQL and keeps secrets out of the code."""

    def test_database_is_mysql(self):
        self.assertEqual(connection.vendor, 'mysql')

    def test_custom_user_model_is_used(self):
        self.assertEqual(settings.AUTH_USER_MODEL, 'accounts.User')


class UserModelTests(TestCase):
    def test_new_user_is_a_student_by_default(self):
        user = User.objects.create_user(username='s1', password=PASSWORD)
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertTrue(user.is_student)
        self.assertEqual(user.staff_level, '')

    def test_password_is_hashed_not_stored_as_plain_text(self):
        user = User.objects.create_user(username='s2', password=PASSWORD)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_staff_level_helpers(self):
        lecturer = User.objects.create_user(
            username='l1', password=PASSWORD, role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER
        )
        manager = User.objects.create_user(
            username='m1', password=PASSWORD, role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER
        )
        coordinator = User.objects.create_user(
            username='c1', password=PASSWORD, role=User.Role.STAFF, staff_level=User.StaffLevel.COORDINATOR
        )
        self.assertTrue(lecturer.is_lecturer)
        self.assertFalse(lecturer.is_course_manager)
        self.assertTrue(manager.is_course_manager)
        self.assertTrue(coordinator.is_coordinator)
        for user in (lecturer, manager, coordinator):
            self.assertTrue(user.is_staff_member)
            self.assertFalse(user.is_admin_role)

    def test_createsuperuser_makes_an_administrator(self):
        admin = User.objects.create_superuser(username='root1', password=PASSWORD)
        self.assertEqual(admin.role, User.Role.ADMIN)

    def test_admin_role_helper(self):
        admin = User.objects.create_user(username='a1', password=PASSWORD, role=User.Role.ADMIN)
        self.assertTrue(admin.is_admin_role)
        self.assertFalse(admin.is_staff_member)

    def test_staff_must_have_a_level(self):
        user = User(username='l2', role=User.Role.STAFF)
        with self.assertRaises(ValidationError):
            user.clean()

    def test_students_cannot_have_a_staff_level(self):
        user = User(username='s3', role=User.Role.STUDENT, staff_level=User.StaffLevel.LECTURER)
        with self.assertRaises(ValidationError):
            user.clean()


class HomePageTests(TestCase):
    def test_home_page_loads(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Attendance Management System')


class UserManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('boss', password=PASSWORD, role=User.Role.ADMIN)
        cls.division = Division.objects.create(name='BCS')
        cls.course = Course.objects.create(division=cls.division, code='SWE', name='Software Engineering')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_admin_adds_a_student(self):
        data = {'username': 'stud1', 'first_name': 'Sam', 'last_name': 'Lee', 'email': '',
                'role': User.Role.STUDENT, 'staff_level': '', 'division': '',
                'course': self.course.pk, 'year': 2,
                'password1': PASSWORD, 'password2': PASSWORD}
        self.assertRedirects(self.client.post(reverse('accounts:user-add'), data),
                             reverse('accounts:user-list'))
        self.assertEqual(User.objects.get(username='stud1').course, self.course)

    def test_student_without_course_is_rejected(self):
        data = {'username': 'stud2', 'role': User.Role.STUDENT,
                'password1': PASSWORD, 'password2': PASSWORD}
        self.assertEqual(self.client.post(reverse('accounts:user-add'), data).status_code, 200)
        self.assertFalse(User.objects.filter(username='stud2').exists())

    def test_admin_switches_an_account_off(self):
        user = User.objects.create_user('lec1', password=PASSWORD, role=User.Role.STAFF,
                                        staff_level=User.StaffLevel.LECTURER)
        data = {'username': 'lec1', 'role': User.Role.STAFF,
                'staff_level': User.StaffLevel.LECTURER}  # is_active left out = off
        self.client.post(reverse('accounts:user-edit', args=[user.pk]), data)
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_each_role_sees_its_own_home_page(self):
        self.assertContains(self.client.get(reverse('home')), 'Administrator home')
        lecturer = User.objects.create_user('lec2', role=User.Role.STAFF,
                                            staff_level=User.StaffLevel.LECTURER)
        self.client.force_login(lecturer)
        self.assertContains(self.client.get(reverse('home')), 'Staff home')
        student = User.objects.create_user('stud3', role=User.Role.STUDENT)
        self.client.force_login(student)
        self.assertContains(self.client.get(reverse('home')), 'Student home')

    def test_only_administrators_can_manage_users(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('accounts:user-list')).status_code, 302)
        for role in [User.Role.STUDENT, User.Role.STAFF]:
            user = User.objects.create_user(role.lower(), role=role)
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('accounts:user-list')).status_code, 403)
            self.assertEqual(self.client.get(reverse('accounts:user-add')).status_code, 403)
