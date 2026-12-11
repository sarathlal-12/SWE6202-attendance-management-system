"""Render the attendance workbook's fixed print area directly to PDF."""
from io import BytesIO
from itertools import accumulate
from xml.etree import ElementTree

from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

PRINT_ROWS = 39
PRINT_COLUMNS = 21
EMU_PER_POINT = 12700
PAGE_MARGIN = 18
THEME_NAMES = ("lt1", "dk1", "lt2", "dk2", "accent1", "accent2",
               "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink")


def worksheet_theme(workbook):
    drawing = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    scheme = ElementTree.fromstring(workbook.loaded_theme).find(f".//{drawing}clrScheme")
    return [next(iter(scheme.find(drawing + name))).attrib for name in THEME_NAMES]


def cell_color(color, theme, default=black):
    if color is None:
        return default
    if color.type == "rgb":
        return HexColor("#" + color.rgb[-6:])
    if color.type == "theme":
        entry = theme[color.theme]
        base = HexColor("#" + (entry.get("lastClr") or entry["val"]))
        tint = color.tint
        channels = (base.red, base.green, base.blue)
        return type(base)(*(channel * (1 + tint) if tint < 0 else channel + (1 - channel) * tint
                            for channel in channels))
    return default


def draw_text(pdf, cell, box, theme):
    x, y, width, height = box
    value = cell.value
    if value is None:
        return
    lines = (f"{value:.1%}" if cell.number_format == "0.0%" else str(value)).splitlines()
    if not lines:
        return
    alignment = cell.alignment
    rotated = alignment.textRotation == 90
    if rotated:
        pdf.saveState()
        pdf.translate(x + width, y)
        pdf.rotate(90)
        x, y, width, height = 0, 0, height, width
    face = "Helvetica-Bold" if cell.font.bold else "Helvetica"
    size = cell.font.sz or 11
    longest = max(pdf.stringWidth(line, face, size) for line in lines)
    size *= min(1, (width - 4) / max(1, longest), (height - 2) / (len(lines) * size * 1.15))
    pdf.setFont(face, size)
    pdf.setFillColor(cell_color(cell.font.color, theme))
    baseline = y + (height + (len(lines) - 1) * size * 1.15) / 2 - size * 0.35
    for line in lines:
        if alignment.horizontal == "center":
            pdf.drawCentredString(x + width / 2, baseline, line)
        elif alignment.horizontal == "right" or (alignment.horizontal is None and isinstance(value, (float, int))):
            pdf.drawRightString(x + width - 2, baseline, line)
        else:
            pdf.drawString(x + 2, baseline, line)
        baseline -= size * 1.15
    if rotated:
        pdf.restoreState()


def draw_sheet(pdf, sheet, theme, page_width, page_height):
    widths = [48] * PRINT_COLUMNS
    for dimension in sheet.column_dimensions.values():
        for index in range(dimension.min - 1, dimension.max):
            widths[index] = (dimension.width * 7 + 5) * 0.75
    columns = [0, *accumulate(widths)]
    rows = [0, *accumulate(sheet.row_dimensions[row].height or 15 for row in range(1, PRINT_ROWS + 1))]
    scale = min((page_width - 2 * PAGE_MARGIN) / columns[-1], (page_height - 2 * PAGE_MARGIN) / rows[-1])
    pdf.translate((page_width - columns[-1] * scale) / 2, page_height - PAGE_MARGIN)
    pdf.scale(scale, scale)

    merged = {coordinate: area for area in sheet.merged_cells.ranges for coordinate in area.cells}
    text_cells = []
    for row in sheet.iter_rows(max_row=PRINT_ROWS, max_col=PRINT_COLUMNS):
        for cell in row:
            col, line = cell.column, cell.row
            x, right = columns[col - 1], columns[col]
            y, top = -rows[line], -rows[line - 1]
            area = merged.get((line, col))
            if cell.fill.patternType == "solid" and (not area or (line, col) == (area.min_row, area.min_col)):
                fill_right = columns[area.max_col] if area else right
                fill_bottom = -rows[area.max_row] if area else y
                pdf.setFillColor(cell_color(cell.fill.fgColor, theme))
                pdf.rect(x, fill_bottom, fill_right - x, top - fill_bottom, fill=1, stroke=0)
            for side, edge, coordinates in (
                (cell.border.left, not area or col == area.min_col, (x, y, x, top)),
                (cell.border.right, not area or col == area.max_col, (right, y, right, top)),
                (cell.border.top, not area or line == area.min_row, (x, top, right, top)),
                (cell.border.bottom, not area or line == area.max_row, (x, y, right, y)),
            ):
                if edge and side and side.style:
                    pdf.setLineWidth(0.7 if side.style in ("medium", "thick") else 0.35)
                    pdf.setStrokeColor(cell_color(side.color, theme))
                    pdf.line(*coordinates)
            if cell.value is not None:
                if area:
                    right, y = columns[area.max_col], -rows[area.max_row]
                if col == 4 and 4 <= line <= 7:
                    right = columns[-1]
                text_cells.append((cell, (x, y, right - x, top - y)))

    for cell, box in text_cells:
        draw_text(pdf, cell, box, theme)
    for image in sheet._images:
        anchor = image.anchor
        start = anchor._from
        x = columns[start.col] + start.colOff / EMU_PER_POINT
        top = -rows[start.row] - start.rowOff / EMU_PER_POINT
        if hasattr(anchor, "to"):
            end = anchor.to
            width = columns[end.col] + end.colOff / EMU_PER_POINT - x
            height = top + rows[end.row] + end.rowOff / EMU_PER_POINT
        else:
            width, height = anchor.ext.cx / EMU_PER_POINT, anchor.ext.cy / EMU_PER_POINT
        pdf.drawImage(ImageReader(BytesIO(image._data())), x, top - height, width, height, mask="auto")


def write_pdf(output, workbook):
    page_size = landscape(A4)
    # Keep content streams readable so the download test can check real report data.
    pdf = Canvas(output, pagesize=page_size, pageCompression=0)
    theme = worksheet_theme(workbook)
    for sheet in workbook:
        draw_sheet(pdf, sheet, theme, *page_size)
        pdf.showPage()
    pdf.save()
