from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from academics.models import Module
from accounts.models import User
from .forms import AddStudentsForm, StudentModulesForm
from .models import Enrolment


def admin_only(view):
    """Only Administrators can manage enrolments."""
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin_role:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


@admin_only
def overview(request):
    query = request.GET.get("q", "").strip()
    students = (User.objects.filter(role=User.Role.STUDENT).select_related("course")
                .annotate(module_count=Count("enrolments")).order_by("last_name", "first_name"))
    modules = (Module.objects.select_related("course")
               .annotate(student_count=Count("enrolments")))
    if query:
        students = students.filter(Q(username__icontains=query) | Q(first_name__icontains=query) |
                                   Q(last_name__icontains=query) | Q(course__code__icontains=query))
        modules = modules.filter(Q(code__icontains=query) | Q(name__icontains=query) |
                                 Q(course__code__icontains=query))
    return render(request, "enrolments/overview.html",
                  {"q": query, "students": students, "modules": modules})


@admin_only
@require_http_methods(["GET", "POST"])
def student_modules(request, pk):
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT)
    if student.course is None:
        messages.error(request, "Give this student a course and year first (Users → Edit).")
        return redirect("enrolments:overview")
    current = Module.objects.filter(enrolments__student=student)
    form = StudentModulesForm(request.POST or None, student=student,
                              initial={"modules": current})
    if request.method == "POST" and form.is_valid():
        chosen = set(form.cleaned_data["modules"])
        # Remove the unticked modules, then add the newly ticked ones.
        Enrolment.objects.filter(student=student).exclude(module__in=chosen).delete()
        for module in chosen - set(current):
            Enrolment.objects.create(student=student, module=module)
        messages.success(request, "Modules saved.")
        return redirect("enrolments:overview")
    return render(request, "enrolments/student_modules.html", {"form": form, "student": student})


@admin_only
@require_http_methods(["GET", "POST"])
def module_students(request, pk):
    module = get_object_or_404(Module.objects.select_related("course"), pk=pk)
    form = AddStudentsForm(request.POST or None, module=module)
    if request.method == "POST" and form.is_valid():
        for student in form.cleaned_data["students"]:
            Enrolment.objects.create(student=student, module=module)
        messages.success(request, "Students added.")
        return redirect("enrolments:module-students", pk=module.pk)
    enrolments = module.enrolments.select_related("student")
    return render(request, "enrolments/module_students.html",
                  {"module": module, "enrolments": enrolments, "form": form})


@admin_only
@require_POST
def remove(request, pk):
    enrolment = get_object_or_404(Enrolment, pk=pk)
    enrolment.delete()
    messages.success(request, "Student removed from module.")
    return redirect("enrolments:module-students", pk=enrolment.module_id)
