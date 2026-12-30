import io
import re

from app.models.test_case import TestCase
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


def export_test_cases_to_excel(
    rows: list[tuple[TestCase, str | None]],
) -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = "Test Cases"

    headers = [
        "Code",
        "SRS Section",
        "Module",
        "Title",
        "Type",
        "Pre-conditions",
        "Test Steps",
        "Test Data",
        "Expected Result",
        "Priority",
        "Status",
    ]
    ws.append(headers)
    header_fill = PatternFill(
        start_color="1F4E78", end_color="1F4E78", fill_type="solid"
    )
    header_font = Font(color="FFFFFF", bold=True)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for tc, section_heading in rows:
        if isinstance(tc.steps, list):
            cleaned_steps = [
                re.sub(
                    r"^(?:(?:bước|step)\s*)?\d+[\.\):\-]\s*",
                    "",
                    str(step).strip(),
                    flags=re.IGNORECASE,
                )
                for step in tc.steps
            ]
            steps_text = "\n".join(
                f"{i}. {s}" for i, s in enumerate(cleaned_steps, start=1)
            )
        else:
            steps_text = str(tc.steps or "")
        ws.append(
            [
                tc.code,
                section_heading or "",
                tc.module,
                tc.title,
                tc.test_type,
                tc.preconditions or "",
                steps_text,
                tc.test_data or "",
                tc.expected_result,
                tc.priority,
                tc.status,
            ]
        )
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    col_widths = {
        "A": 12,
        "B": 28,
        "C": 20,
        "D": 32,
        "E": 14,
        "F": 28,
        "G": 42,
        "H": 30,
        "I": 36,
        "J": 12,
        "K": 12,
    }
    for col_letter, width in col_widths.items():
        ws.column_dimensions[col_letter].width = width

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer
