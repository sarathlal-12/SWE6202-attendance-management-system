"""Fill the local database with the same made-up demo data on every laptop (SCRUM-103).

    python manage.py seed_demo --password <a password you choose>

or put DEMO_PASSWORD=<a password you choose> in your .env and run `python manage.py seed_demo`.

* Development only: it refuses to run when DEBUG is off.
* Safe to run again the same day: nothing is duplicated. Class dates are set from today.
* Everything is separate from real records: demo codes start with DEMO and usernames with demo_.
* All names and student IDs are made up.
* Saving marks runs the usual checks, so demo alerts and simulated emails appear too.
"""
import os
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from academics.models import ClassSession, Course, Division, Module, Room
from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

P, L, A = AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.LATE, AttendanceRecord.Status.ABSENT
MARK = {"P": P, "L": L, "A": A}
WEEKS = 6  # past classes per module, one a week

# username, first name, last name, made-up student ID, course key, marks for the past classes
STUDENTS = [
    ("demo_student1", "Maya", "Carter", "9900001", "SWE", "PPPPPP"),
    ("demo_student2", "Omar", "Haddad", "9900002", "SWE", "PLPPLP"),
    ("demo_student3", "Leah", "Brooks", "9900003", "SWE", "PPPAAA"),
    ("demo_student4", "Ravi", "Menon", "9900004", "SWE", "PAPAPA"),
    ("demo_student5", "Sara", "Nolan", "9900005", "SWE", "PPPPLP"),
    ("demo_student6", "Yusuf", "Patel", "9900006", "SWE", "APPPPA"),
    ("demo_student7", "Nina", "Ortiz", "9900007", "BUS", "PPLPPP"),
    ("demo_student8", "Adam", "Price", "9900008", "BUS", "AAPPAP"),
]


class Command(BaseCommand):
    help = "Fill the local database with made-up demo data (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Password for every demo account (or set DEMO_PASSWORD).")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo only runs while developing (DJANGO_DEBUG=1).")
        password = options["password"] or os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError("Choose a password: --password <password> or DEMO_PASSWORD in .env.")
        with transaction.atomic():
            counts = self.seed(password)
        self.stdout.write(self.style.SUCCESS(
            "Demo data ready: {users} accounts, {classes} classes, {marks} marks. "
            "Log in as demo_admin, demo_coordinator, demo_manager, demo_lecturer or demo_student1.".format(**counts)
        ))

    def user(self, username, password, **fields):
        user, _ = User.objects.update_or_create(username=username, defaults=fields)
        user.set_password(password)
        user.save()
        return user

    def seed(self, password):
        division, _ = Division.objects.get_or_create(name="Demo Division")
        courses = {
            "SWE": Course.objects.get_or_create(code="DEMO-SWE", defaults={
                "division": division, "name": "Software Engineering (demo)"})[0],
            "BUS": Course.objects.get_or_create(code="DEMO-BUS", defaults={
                "division": division, "name": "Business Management (demo)"})[0],
        }
        staff = {"role": User.Role.STAFF}
        lecturer = self.user("demo_lecturer", password, first_name="Priya", last_name="Shah",
                             staff_level=User.StaffLevel.LECTURER, **staff)
        lecturer2 = self.user("demo_lecturer2", password, first_name="James", last_name="Reid",
                              staff_level=User.StaffLevel.LECTURER, **staff)
        self.user("demo_admin", password, first_name="Alex", last_name="Morgan", role=User.Role.ADMIN)
        self.user("demo_coordinator", password, first_name="Hana", last_name="Kato",
                  staff_level=User.StaffLevel.COORDINATOR, division=division, **staff)
        self.user("demo_manager", password, first_name="Daniel", last_name="Evans",
                  staff_level=User.StaffLevel.COURSE_MANAGER, course=courses["SWE"], **staff)

        modules = [
            (courses["SWE"], "DEMO6201", "Agile Programming", lecturer, 9),
            (courses["SWE"], "DEMO6202", "Database Systems", lecturer, 11),
            (courses["SWE"], "DEMO6203", "Web Development", lecturer2, 13),
            (courses["BUS"], "DEMO6101", "Marketing Principles", lecturer2, 15),
        ]
        rooms = [Room.objects.get_or_create(name=f"Demo Room {n}")[0] for n in (1, 2)]

        students = []
        for username, first, last, student_id, course_key, marks in STUDENTS:
            student = self.user(username, password, first_name=first, last_name=last, role=User.Role.STUDENT,
                                course=courses[course_key], year=3, student_id=student_id)
            students.append((student, course_key, marks))

        today = timezone.localdate()
        now = timezone.localtime()
        class_count = mark_count = 0
        for index, (course, code, name, teacher, hour) in enumerate(modules):
            module, _ = Module.objects.update_or_create(
                course=course, level=6, code=code, defaults={"name": name, "assigned_lecturer": teacher})
            room = rooms[index % 2]
            enrolled = [(s, marks) for s, key, marks in students if s.course_id == course.pk]
            for student, _ in enrolled:
                Enrolment.objects.get_or_create(student=student, module=module)

            for week in range(WEEKS, 0, -1):
                day = today - timedelta(weeks=week)
                session, _ = ClassSession.objects.get_or_create(
                    module=module, date=day, start_time=time(hour), defaults={
                        "end_time": time(hour + 1, 30), "room": room, "lecturer": teacher})
                class_count += 1
                for student, marks in enrolled:
                    _, created = AttendanceRecord.objects.get_or_create(
                        session=session, student=student, defaults={"status": MARK[marks[WEEKS - week]]})
                    mark_count += created

            # Next week's class, so the timetable shows what is coming.
            ClassSession.objects.get_or_create(
                module=module, date=today + timedelta(weeks=1), start_time=time(hour), defaults={
                    "end_time": time(hour + 1, 30), "room": room, "lecturer": teacher})
            class_count += 1

        # A class running right now for demo_lecturer, so Take Attendance and Check In have something.
        agile = Module.objects.get(course=courses["SWE"], level=6, code="DEMO6201")
        start = max(now - timedelta(minutes=30), datetime.combine(today, time(0), now.tzinfo)).time()
        end = min(now + timedelta(minutes=90), datetime.combine(today, time(23, 59), now.tzinfo)).time()
        if not ClassSession.objects.filter(module=agile, date=today).exists():
            ClassSession.objects.create(module=agile, date=today, start_time=start.replace(second=0, microsecond=0),
                                        end_time=end.replace(second=0, microsecond=0), room=rooms[0],
                                        lecturer=lecturer)
        class_count += 1

        return {"users": 5 + len(STUDENTS), "classes": class_count, "marks": mark_count}
