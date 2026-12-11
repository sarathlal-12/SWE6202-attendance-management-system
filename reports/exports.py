from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from django.views.decorators.http import require_safe
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from accounts.models import User
from attendance.models import AttendanceRecord
from enrolments.models import Enrolment

from .views import export_modules, report_sessions

HEADERS = ("Student", "Student ID", "Class date", "Class time", "Attendance", "Attendance %")


def module_rows(module, sessions):
    sessions = list(sessions.filter(module=module).order_by("date", "start_time", "pk"))
    records = AttendanceRecord.objects.filter(session_id__in=[session.pk for session in sessions])
    marks = {(student, session): status for student, session, status in
             records.values_list("student_id", "session_id", "status")}
    enrolled = Enrolment.objects.filter(
        module=module, student__role=User.Role.STUDENT, student__course=module.course,
    ).values("student_id")
    students = User.objects.filter(
        Q(pk__in=enrolled) | Q(pk__in=records.values("student_id"))
    ).order_by("last_name", "first_name", "username")
    status_labels = dict(AttendanceRecord.Status.choices)
    attended = {AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.LATE}

    for student in students:
        statuses = [marks.get((student.pk, session.pk)) for session in sessions]
        marked = sum(status is not None for status in statuses)
        percent = sum(status in attended for status in statuses) / marked if marked else None
        name = student.get_full_name() or student.username
        for session, status in zip(sessions, statuses):
            yield name, student.student_id or "", session.date, session.time_range, (
                status_labels.get(status, "Not marked")
            ), percent
        if not sessions:
            yield name, student.student_id or "", None, "", "No classes", None

    if not students:
        for session in sessions:
            yield "", "", session.date, session.time_range, "No students", None


def write_excel(output, title, rows):
    book = Workbook()
    sheet = book.active
    sheet.title = "Attendance"
    sheet.cell(1, 1, title).data_type = "s"
    sheet.append(HEADERS)
    for row_number, row in enumerate(rows, start=3):
        sheet.append(row)
        for cell in sheet[row_number]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
        sheet.cell(row_number, 3).number_format = "yyyy-mm-dd"
        sheet.cell(row_number, 6).number_format = "0.0%"
    sheet.freeze_panes = "C3"
    sheet.auto_filter.ref = f"A2:F{sheet.max_row}"
    for column, width in zip("ABCDEF", [35, 15, 16, 18, 18, 18]):
        sheet.column_dimensions[column].width = width
    book.save(output)


def write_pdf(output, title, rows):
    styles = getSampleStyleSheet()
    body = styles["BodyText"]

    def paragraph(value):
        return Paragraph(escape(str(value)), body)

    data = [[paragraph(header) for header in HEADERS]]
    for name, student_id, date, time, status, percent in rows:
        data.append([paragraph(value) for value in (
            name, student_id, date or "", time, status,
            f"{percent:.1%}" if percent is not None else "",
        )])
    if len(data) == 1:
        data.append([paragraph("No attendance data"), "", "", "", "", ""])
    table = LongTable(data, colWidths=[205, 85, 100, 100, 110, 100], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DFE7F1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    document = SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=35, rightMargin=35)
    document.build([
        Paragraph(escape(title), styles["Title"]),
        Paragraph("Late counts as attended. Unmarked classes are excluded from percentages.", body),
        Spacer(1, 12),
        table,
    ])


@login_required
@require_safe
def module_export(request, pk, file_type):
    sessions = report_sessions(request.user)
    module = get_object_or_404(export_modules(request.user, sessions), pk=pk)
    output = BytesIO()
    title = f"{module.code} - {module.name} ({module.course.code}, level {module.level})"
    writers = {
        "xlsx": (write_excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "pdf": (write_pdf, "application/pdf"),
    }
    writer, content_type = writers[file_type]
    writer(output, title, module_rows(module, sessions))
    output.seek(0)
    response = FileResponse(
        output, as_attachment=True, content_type=content_type,
        filename=f"attendance-{slugify(module.code) or module.pk}.{file_type}",
    )
    response["Cache-Control"] = "private, no-store"
    return response
