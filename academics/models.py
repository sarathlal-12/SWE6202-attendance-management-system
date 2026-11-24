from django.core.validators import MinValueValidator
from django.db import models


class Division(models.Model):
    name = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Course(models.Model):
    # Keep the division in place while it still has courses.
    division = models.ForeignKey(Division, on_delete=models.PROTECT, related_name="courses")
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=160)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} — {self.name}"


class Module(models.Model):
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="modules")
    # The level belongs to this module in its course.
    level = models.PositiveSmallIntegerField("year / level", validators=[MinValueValidator(1)])
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=160)

    class Meta:
        ordering = ["course__code", "level", "code"]
        constraints = [
            models.UniqueConstraint(fields=["course", "level", "code"], name="unique_course_level_module")
        ]

    def __str__(self):
        return f"{self.code} — {self.name}"
