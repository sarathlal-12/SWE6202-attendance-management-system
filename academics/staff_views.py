from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from accounts.models import User

from .models import ClassSession, Course, Module


def lecturer_classes(lecturer):
    return ClassSession.objects.filter(lecturer=lecturer).select_related("module__course", "room")


def class_enrolments(session):
    """The students of one class. Also used by the attendance sheet (SCRUM-16)."""
    # A programme transfer can leave an old enrolment in place.
    return session.module.enrolments.filter(
        student__role=User.Role.STUDENT,
        student__course_id=session.module.course_id,
    ).select_related("student").order_by("student__last_name", "student__first_name", "student__username")


@login_required
@require_safe
def staff_area(request):
    user = request.user
    if user.is_lecturer:
        classes = list(lecturer_classes(user))
        modules = {session.module_id: session.module for session in classes}
        return render(request, "academics/staff_area.html", {
            "classes": classes,
            "modules": modules.values(),
        })

    if user.is_course_manager and user.course_id:
        courses = Course.objects.filter(pk=user.course_id)
    elif user.is_coordinator and user.division_id:
        courses = Course.objects.filter(division_id=user.division_id).prefetch_related(
            Prefetch("people", queryset=User.objects.filter(
                role=User.Role.STAFF, staff_level=User.StaffLevel.COURSE_MANAGER,
            ).order_by("last_name", "first_name", "username"), to_attr="staff_managers")
        )
    else:
        raise PermissionDenied

    # The timetable is the source of teaching assignments. A lecturer may teach the same module several times.
    sessions = ClassSession.objects.filter(
        lecturer__role=User.Role.STAFF, lecturer__staff_level=User.StaffLevel.LECTURER,
    ).select_related("lecturer").order_by("lecturer__last_name", "lecturer__first_name", "lecturer__username")
    modules = Module.objects.prefetch_related(
        Prefetch("class_sessions", queryset=sessions, to_attr="staff_sessions")
    )
    courses = courses.prefetch_related(Prefetch("modules", queryset=modules))
    course_sections = [
        {
            "course": course,
            "modules": [
                (module, {session.lecturer_id: session.lecturer for session in module.staff_sessions}.values())
                for module in course.modules.all()
            ],
        }
        for course in courses
    ]
    return render(request, "academics/staff_area.html", {"course_sections": course_sections})


@login_required
@require_safe
def staff_class_students(request, pk):
    if not request.user.is_lecturer:
        raise PermissionDenied

    # Look the class up within the lecturer's timetable, including for direct URL visits.
    session = get_object_or_404(lecturer_classes(request.user), pk=pk)
    return render(request, "academics/staff_class_students.html", {
        "session": session,
        "enrolments": class_enrolments(session),
    })
