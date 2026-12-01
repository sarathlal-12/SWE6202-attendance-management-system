"""Tests for SCRUM-15: the administrator creates the class timetable."""
from datetime import date, time, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from .models import ClassSession, Course, Division, Module, Room

MONDAY = date(2027, 1, 4)


class TimetableTestData(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", role=User.Role.ADMIN)
        cls.lecturer = User.objects.create_user(
            "lect1", first_name="Sara", last_name="Malik",
            role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.other_lecturer = User.objects.create_user(
            "lect2", first_name="Omar", last_name="Ali",
            role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER,
        )
        cls.manager = User.objects.create_user(
            "cm1", first_name="Course", last_name="Manager",
            role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER,
        )
        division = Division.objects.create(name="Computing")
        course = Course.objects.create(division=division, code="SWE", name="Software Engineering")
        cls.module = Module.objects.create(course=course, level=6, code="SWE6202", name="Agile Programming")
        cls.room = Room.objects.create(name="B-204")
        cls.other_room = Room.objects.create(name="Lab 3")

    def make(self, **changes):
        """An unsaved class, Monday 09:00–11:00 in B-204 with Sara, with any field changed."""
        fields = dict(module=self.module, date=MONDAY, start_time=time(9), end_time=time(11),
                      room=self.room, lecturer=self.lecturer)
        fields.update(changes)
        return ClassSession(**fields)

    def form_data(self, **changes):
        data = {"module": self.module.pk, "date": MONDAY.isoformat(), "start_time": "09:00",
                "end_time": "11:00", "room": self.room.pk, "lecturer": self.lecturer.pk, "weeks": 1}
        data.update(changes)
        return data


class ClassRulesTests(TimetableTestData):
    """The rules live on the model, so they apply on every page that saves a class."""

    def test_a_valid_class_saves(self):
        session = self.make()
        session.full_clean()
        session.save()
        self.assertEqual(str(session), "SWE6202 on Mon 04 Jan 2027, 09:00–11:00 in B-204")

    def test_class_must_end_after_it_starts(self):
        with self.assertRaises(ValidationError) as error:
            self.make(start_time=time(11), end_time=time(9)).full_clean()
        self.assertIn("end_time", error.exception.message_dict)

    def test_only_lecturer_level_staff_can_teach(self):
        for user in (self.manager, self.admin):
            with self.subTest(user=user.username), self.assertRaises(ValidationError) as error:
                self.make(lecturer=user).full_clean()
            self.assertIn("lecturer", error.exception.message_dict)

    def test_same_room_at_overlapping_time_is_blocked(self):
        self.make().save()
        clash = self.make(lecturer=self.other_lecturer, start_time=time(10), end_time=time(12))
        with self.assertRaisesMessage(ValidationError, "Room B-204 is already booked"):
            clash.full_clean()

    def test_same_lecturer_at_overlapping_time_is_blocked(self):
        self.make().save()
        clash = self.make(room=self.other_room, start_time=time(8), end_time=time(9, 30))
        with self.assertRaisesMessage(ValidationError, "Sara Malik is already teaching"):
            clash.full_clean()

    def test_back_to_back_classes_are_fine(self):
        self.make().save()
        self.make(start_time=time(11), end_time=time(13)).full_clean()  # 11:00 start, 11:00 end: no clash

    def test_different_room_and_lecturer_at_same_time_is_fine(self):
        self.make().save()
        self.make(room=self.other_room, lecturer=self.other_lecturer).full_clean()

    def test_same_room_on_another_day_is_fine(self):
        self.make().save()
        self.make(date=MONDAY + timedelta(days=1)).full_clean()

    def test_editing_a_class_does_not_clash_with_itself(self):
        session = self.make()
        session.save()
        session.end_time = time(12)
        session.full_clean()


class TimetablePageTests(TimetableTestData):
    def setUp(self):
        self.client.force_login(self.admin)

    def url(self, name, *args):
        return reverse("academics:" + name, args=args)

    def test_admin_adds_a_class(self):
        response = self.client.post(self.url("class-add"), self.form_data())
        self.assertRedirects(response, self.url("timetable"))
        session = ClassSession.objects.get()
        self.assertEqual((session.date, session.room, session.lecturer), (MONDAY, self.room, self.lecturer))

    def test_timetable_lists_upcoming_classes_and_hides_past_ones(self):
        self.make().save()
        self.make(date=date(2020, 1, 6)).save()
        page = self.client.get(self.url("timetable"))
        self.assertContains(page, "Mon 04 Jan 2027")
        self.assertContains(page, "Sara Malik")
        self.assertNotContains(page, "2020")
        self.assertContains(self.client.get(self.url("timetable"), {"past": "1"}), "Mon 06 Jan 2020")

    def test_search_by_module_room_or_lecturer(self):
        self.make().save()
        for q in ["SWE6202", "agile", "B-204", "Malik"]:
            with self.subTest(q=q):
                self.assertContains(self.client.get(self.url("timetable"), {"q": q}), "Mon 04 Jan 2027")
        self.assertContains(self.client.get(self.url("timetable"), {"q": "nothing"}), "No classes found.")

    def test_lecturer_list_only_offers_active_lecturers(self):
        User.objects.filter(pk=self.other_lecturer.pk).update(is_active=False)
        page = self.client.get(self.url("class-add"))
        self.assertContains(page, "Sara Malik")
        self.assertNotContains(page, "Omar Ali")
        self.assertNotContains(page, "Course Manager")

    def test_clash_is_shown_and_nothing_is_saved(self):
        self.make().save()
        response = self.client.post(self.url("class-add"),
                                    self.form_data(lecturer=self.other_lecturer.pk, start_time="10:00"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Room B-204 is already booked")
        self.assertEqual(ClassSession.objects.count(), 1)

    def test_repeat_weekly_creates_one_class_per_week(self):
        response = self.client.post(self.url("class-add"), self.form_data(weeks=12), follow=True)
        self.assertContains(response, "12 weekly classes added.")
        dates = list(ClassSession.objects.values_list("date", flat=True))
        self.assertEqual(dates, [MONDAY + timedelta(weeks=n) for n in range(12)])

    def test_repeat_with_a_clash_in_a_later_week_saves_nothing(self):
        self.make(date=MONDAY + timedelta(weeks=2), lecturer=self.other_lecturer).save()  # week 3 room taken
        response = self.client.post(self.url("class-add"), self.form_data(weeks=4))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Week 3 (Mon 18 Jan): Room B-204 is already booked")
        self.assertEqual(ClassSession.objects.count(), 1)

    def test_repeat_is_limited_to_fifteen_weeks(self):
        response = self.client.post(self.url("class-add"), self.form_data(weeks=16))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ClassSession.objects.exists())

    def test_admin_changes_a_class(self):
        session = self.make()
        session.save()
        page = self.client.get(self.url("class-edit", session.pk))
        self.assertNotContains(page, "Repeat weekly")  # repeating is only for new classes
        data = self.form_data(room=self.other_room.pk, start_time="13:00", end_time="15:00")
        self.assertRedirects(self.client.post(self.url("class-edit", session.pk), data), self.url("timetable"))
        session.refresh_from_db()
        self.assertEqual((session.room, session.start_time), (self.other_room, time(13)))

    def test_admin_removes_a_class(self):
        session = self.make()
        session.save()
        self.assertContains(self.client.get(self.url("class-remove", session.pk)), "SWE6202")
        self.assertRedirects(self.client.post(self.url("class-remove", session.pk)), self.url("timetable"))
        self.assertFalse(ClassSession.objects.exists())

    def test_rooms_add_rename_and_remove(self):
        self.client.post(self.url("room-add"), {"name": "  C-101  "})
        room = Room.objects.get(name="C-101")  # extra spaces tidied
        self.assertEqual(self.client.post(self.url("room-add"), {"name": "c-101"}).status_code, 200)  # duplicate
        self.client.post(self.url("room-edit", room.pk), {"name": "C-102"})
        room.refresh_from_db()
        self.assertEqual(room.name, "C-102")
        self.client.post(self.url("room-remove", room.pk))
        self.assertFalse(Room.objects.filter(pk=room.pk).exists())

    def test_room_with_classes_cannot_be_removed(self):
        self.make().save()
        response = self.client.post(self.url("room-remove", self.room.pk), follow=True)
        self.assertContains(response, "still has classes")
        self.assertTrue(Room.objects.filter(pk=self.room.pk).exists())

    def test_menu_links_to_the_timetable(self):
        self.assertContains(self.client.get(reverse("home")), f'href="{self.url("timetable")}"')

    def test_only_administrators_can_manage_the_timetable(self):
        session = self.make()
        session.save()
        urls = [self.url("timetable"), self.url("class-add"), self.url("class-edit", session.pk),
                self.url("class-remove", session.pk), self.url("room-add"),
                self.url("room-edit", self.room.pk), self.url("room-remove", self.room.pk)]
        for user in (self.lecturer, User.objects.create_user("s1", role=User.Role.STUDENT)):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.get(urls[0]), f"{reverse('login')}?next={urls[0]}")
