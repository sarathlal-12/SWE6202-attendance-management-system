from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from academics.models import Module


class Enrolment(models.Model):
    """One student taking one module (SCRUM-23).

    The student's course and year are set on the user (SCRUM-13).
    This table only records which modules each student takes.
    """

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrolments",
    )
    # A module that still has students cannot be deleted by mistake.
    module = models.ForeignKey(Module, on_delete=models.PROTECT, related_name="enrolments")
    enrolled_on = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ["module__code", "student__last_name", "student__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["student", "module"], name="unique_student_module")
        ]

    def clean(self):
        """Only students can be enrolled, and only on modules of their own course."""
        super().clean()
        if self.student_id and not self.student.is_student:
            raise ValidationError({"student": "Only students can be enrolled on modules."})
        if self.student_id and self.module_id and self.module.course_id != self.student.course_id:
            raise ValidationError({"module": "This module is not part of the student's course."})

    def __str__(self):
        return f"{self.student} on {self.module.code}"
