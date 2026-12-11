from copy import copy, deepcopy
from io import BytesIO
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from django.views.decorators.http import require_safe
from openpyxl import load_workbook

from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

from .export_pdf import write_pdf
from .views import export_modules, report_sessions

TEMPLATE = Path(__file__).with_name("attendance_template.xlsx")
SESSION_COLUMNS = 13
STUDENT_ROWS = 28
MARKS = {
    AttendanceRecord.Status.PRESENT: "P",
    AttendanceRecord.Status.LATE: "L",
    AttendanceRecord.Status.ABSENT: "A",
}


def attendance_workbook(module, sessions):
    sessions = list(sessions.filter(module=module).select_related("lecturer")
                    .order_by("date", "start_time", "pk"))
    records = AttendanceRecord.objects.filter(session_id__in=[session.pk for session in sessions])
    marks = {(student, session): status for student, session, status in
             records.values_list("student_id", "session_id", "status")}
    enrolled = Enrolment.objects.filter(
        module=module, student__role=User.Role.STUDENT, student__course=module.course,
    ).values("student_id")
    students = User.objects.filter(
        Q(pk__in=enrolled) | Q(pk__in=records.values("student_id"))
    ).order_by("last_name", "first_name", "username")

    roster = []
    for student in students:
        statuses = [marks.get((student.pk, session.pk)) for session in sessions]
        marked = sum(status is not None for status in statuses)
        percent = sum(MARKS.get(status) in ("P", "L") for status in statuses) / marked if marked else None
        roster.append((student, statuses, percent))
    percentages = [percent for _, _, percent in roster if percent is not None]
    average = sum(percentages) / len(percentages) if percentages else None

    book = load_workbook(TEMPLATE)
    template = book.active
    lecturers = {session.lecturer.get_full_name() or session.lecturer.username
                 for session in sessions}
    if module.assigned_lecturer:
        lecturer = module.assigned_lecturer
        lecturers.add(lecturer.get_full_name() or lecturer.username)
    page_number = 0
    for session_start in range(0, max(1, len(sessions)), SESSION_COLUMNS):
        for student_start in range(0, max(1, len(roster)), STUDENT_ROWS):
            sheet = book.copy_worksheet(template)
            for image in template._images:
                sheet.add_image(deepcopy(image))
            page_number += 1
            sheet.title = f"Attendance {page_number}"
            sheet.sheet_view.showGridLines = False
            sheet.print_area = "A1:U39"
            sheet.page_setup.orientation = "landscape"
            sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
            sheet.sheet_properties.pageSetUpPr.fitToPage = True
            sheet.page_setup.fitToWidth = 1
            sheet.page_setup.fitToHeight = 1
            sheet.freeze_panes = "E11"

            for cell, value in (
                ("D4", module.course.name),
                ("D5", module.code),
                ("D6", module.name),
                ("D7", ", ".join(sorted(lecturers))),
                ("A8", "CLASS LIST  ::  P Present | L Late | A Absent | - Not marked"),
            ):
                sheet[cell] = value
                sheet[cell].data_type = "s"

            for index, session in enumerate(sessions[session_start:session_start + SESSION_COLUMNS], start=5):
                sheet.cell(9, index, f"Class {session_start + index - 4}")
                cell = sheet.cell(10, index, f"{session.date:%d/%m/%Y}\n{session.time_range}")
                alignment = copy(cell.alignment)
                alignment.wrap_text = True
                cell.alignment = alignment
            for row, (student, statuses, percent) in enumerate(roster[student_start:student_start + STUDENT_ROWS], 11):
                sheet.cell(row, 1, student_start + row - 10)
                for column, value in enumerate(
                    (student.student_id or "", student.first_name or student.username, student.last_name),
                    start=2,
                ):
                    sheet.cell(row, column, value).data_type = "s"
                for column, status in enumerate(statuses[session_start:session_start + SESSION_COLUMNS], 5):
                    sheet.cell(row, column, MARKS.get(status, "-"))
                sheet.cell(row, 18, percent).number_format = "0.0%"
            sheet["R39"] = average
            sheet["R39"].number_format = "0.0%"

    book.remove(template)
    return book


@login_required
@require_safe
def module_export(request, pk, file_type):
    sessions = report_sessions(request.user)
    module = get_object_or_404(export_modules(request.user, sessions), pk=pk)
    output = BytesIO()
    workbook = attendance_workbook(module, sessions)
    if file_type == "pdf":
        write_pdf(output, workbook)
        content_type = "application/pdf"
    else:
        workbook.save(output)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    output.seek(0)
    response = FileResponse(
        output, as_attachment=True, content_type=content_type,
        filename=f"attendance-{slugify(module.code) or module.pk}.{file_type}",
    )
    response["Cache-Control"] = "private, no-store"
    return response
