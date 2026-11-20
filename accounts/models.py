from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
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

    objects = AttendanceUserManager()

    def clean(self):
        """Staff must have a level; administrators and students must not."""
        super().clean()
        if self.role == self.Role.STAFF and not self.staff_level:
            raise ValidationError({'staff_level': 'Choose a level for this staff member.'})
        if self.role != self.Role.STAFF and self.staff_level:
            raise ValidationError({'staff_level': 'Only staff have a level.'})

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
