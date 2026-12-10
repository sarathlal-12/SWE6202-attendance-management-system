from django.conf import settings
from django.core.exceptions import ValidationError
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
    assigned_lecturer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_modules",
    )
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


# ---- SCRUM-15: class timetable ---------------------------------------------------

class Room(models.Model):
    """A teaching room, e.g. "B-204". Administrators keep this list on the Timetable page."""

    name = models.CharField(max_length=40, unique=True, help_text='For example "B-204" or "Lab 3".')

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ClassSession(models.Model):
    """One timetabled class: a module taught by a lecturer in a room, on a date, between two times.

    Called ClassSession because "class" is a reserved word in Python.
    Attendance (SCRUM-16) and "I'm Present" check-ins (SCRUM-82) will hang off these.
    """

    # PROTECT: a module, room or lecturer that still has classes cannot be deleted by mistake.
    module = models.ForeignKey(Module, on_delete=models.PROTECT, related_name="class_sessions")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="class_sessions")
    lecturer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="class_sessions",
    )
    # SCRUM-26: a cancelled class stays on the timetable but never counts in attendance.
    cancelled = models.BooleanField(default=False)
    cancel_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "class"
        verbose_name_plural = "classes"
        ordering = ["date", "start_time", "module__code"]
        indexes = [models.Index(fields=["date", "start_time"])]

    def __str__(self):
        return f"{self.module.code} on {self.date:%a %d %b %Y}, {self.time_range} in {self.room}"

    @property
    def time_range(self):
        return f"{self.start_time:%H:%M}–{self.end_time:%H:%M}"

    def clashes(self, date=None):
        """Other classes that overlap this one in the same room or with the same lecturer.

        Two classes overlap when each starts before the other ends, so 09:00–10:00
        and 10:00–11:00 do NOT clash. `date` lets the repeat-weekly form check
        future weeks without creating them first.
        """
        found = ClassSession.objects.filter(
            date=date or self.date,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        ).filter(
            models.Q(room_id=self.room_id) | models.Q(lecturer_id=self.lecturer_id)
        ).select_related("module", "room", "lecturer")
        if self.pk:
            found = found.exclude(pk=self.pk)
        return found

    def clash_messages(self, date=None):
        """Plain-English sentences describing each clash (empty list when there are none)."""
        lines = []
        for other in self.clashes(date):
            if other.room_id == self.room_id:
                lines.append(f"Room {other.room} is already booked: {other}.")
            if other.lecturer_id == self.lecturer_id:
                lines.append(f"{other.lecturer.get_full_name() or other.lecturer} "
                             f"is already teaching: {other}.")
        return lines

    def clean(self):
        """Times must make sense, the teacher must be a lecturer, and nothing may be double-booked."""
        super().clean()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "The class must end after it starts."})
        if self.lecturer_id and not self.lecturer.is_lecturer:
            raise ValidationError({"lecturer": "Choose a staff member whose level is Lecturer."})
        # Only check clashes once every field the check needs has a value.
        if all([self.date, self.start_time, self.end_time, self.room_id, self.lecturer_id]):
            problems = self.clash_messages()
            if problems:
                raise ValidationError(problems)
