from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models


class AttendanceUserManager(UserManager):
    """Makes `python manage.py createsuperuser` create an Administrator, not a Student."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """A system user with one of three roles.

    Built on Django's own user model, so usernames, hashed passwords,
    login and the admin panel all work out of the box. We add:

    * role: Administrator, Staff or Student.
    * staff_level: only for staff. Academic Coordinator > Course Manager > Lecturer.

    Which division or course a coordinator or course manager looks after is
    added in SCRUM-13, once the Division and Course models exist (SCRUM-14).
    """

    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrator'
        STAFF = 'STAFF', 'Staff'
        STUDENT = 'STUDENT', 'Student'

    class StaffLevel(models.TextChoices):
        COORDINATOR = 'COORDINATOR', 'Academic Coordinator'
        COURSE_MANAGER = 'COURSE_MANAGER', 'Course Manager'
        LECTURER = 'LECTURER', 'Lecturer'

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    staff_level = models.CharField(
        max_length=20,
        choices=StaffLevel.choices,
        blank=True,
        help_text='Only for staff.',
    )

    division = models.ForeignKey(
        'academics.Division', null=True, blank=True, on_delete=models.PROTECT,
        related_name='coordinators', help_text='For academic coordinators.',
    )
    course = models.ForeignKey(
        'academics.Course', null=True, blank=True, on_delete=models.PROTECT,
        related_name='people', help_text='For course managers and students.',
    )
    year = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text='For students.',
    )
    # SCRUM-16: shown on the attendance sheet. Optional, so older accounts still save;
    # empty is stored as NULL because the ID must be unique.
    student_id = models.CharField(
        'student ID', max_length=7, null=True, blank=True, unique=True,
        validators=[RegexValidator(r'^[0-9]{7}\Z', 'Enter a 7-digit student ID.')],
        help_text='For students. 7 digits.',
    )

    objects = AttendanceUserManager()

    def clean(self):
        """Each role must have exactly the fields that belong to it."""
        super().clean()
        errors = {}
        is_staff = self.role == self.Role.STAFF
        is_student = self.role == self.Role.STUDENT

        # Staff need a level. Admins and students must not have one.
        if is_staff and not self.staff_level:
            errors['staff_level'] = 'Choose a level for this staff member.'
        if not is_staff and self.staff_level:
            errors['staff_level'] = 'Only staff have a level.'

        # Who needs a division, and who needs a course.
        needs_division = is_staff and self.staff_level == self.StaffLevel.COORDINATOR
        needs_course = (
            (is_staff and self.staff_level == self.StaffLevel.COURSE_MANAGER) or is_student
        )

        if needs_division and not self.division:
            errors['division'] = 'Choose the division this coordinator looks after.'
        if not needs_division and self.division:
            errors['division'] = 'Only academic coordinators have a division.'
        if needs_course and not self.course:
            errors['course'] = 'Choose a course.'
        if not needs_course and self.course:
            errors['course'] = 'Only course managers and students have a course.'

        # Year is only for students.
        if is_student and not self.year:
            errors['year'] = "Enter the student's year."
        if not is_student and self.year:
            errors['year'] = 'Only students have a year.'
        if not is_student and self.student_id:
            errors['student_id'] = 'Only students have a student ID.'

        if errors:
            raise ValidationError(errors)

    # Short helpers so views and templates can say `user.is_lecturer`.
    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_staff_member(self):
        # Named this way because Django already uses `is_staff` for admin-panel access.
        return self.role == self.Role.STAFF

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_coordinator(self):
        return self.is_staff_member and self.staff_level == self.StaffLevel.COORDINATOR

    @property
    def is_course_manager(self):
        return self.is_staff_member and self.staff_level == self.StaffLevel.COURSE_MANAGER

    @property
    def is_lecturer(self):
        return self.is_staff_member and self.staff_level == self.StaffLevel.LECTURER

    def __str__(self):
        name = self.get_full_name() or self.username
        if self.is_staff_member and self.staff_level:
            return f'{name} ({self.get_staff_level_display()})'
        return f'{name} ({self.get_role_display()})'
