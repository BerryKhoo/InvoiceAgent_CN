"""Write the AutoCount "Return Request" import file: one Excel per goods return.

Layout copied from the template (ImportFormat.xlsx, Sheet1):

    A1   AutoCount Accounting Return Request
    A3   DocNo          B3  customer's GRN / document number
    A4   Date           B4  today
    A5   DebtorCode     B5  our debtor code (NewCode of the matched branch); blank if not found
    A6   Description    B6  RETURN REQUEST
    A7   BranchCode     B7  our branch code (CUSTOMER Mapping sheet); blank if not found
    A8   CollectBefore  B8  today + 14 days
    A10  ItemCode | UOM | Qty      (header)
    A11+ one row per line (UOM left blank for now)
"""
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook

from .models import ProcessedReturn

TITLE = "AutoCount Accounting Return Request"
DESCRIPTION = "RETURN REQUEST"
COLLECT_DAYS = 14
DATE_FORMAT = "dd/mm/yyyy"  # TODO: confirm with a test import into AutoCount
FIRST_LINE_ROW = 11


class ExportBlocked(Exception):
    pass


def _qty(q: Decimal) -> int | Decimal:
    return int(q) if q == q.to_integral_value() else q


def build_workbook(doc: ProcessedReturn, today: date | None = None) -> bytes:
    if doc.has_errors:
        raise ExportBlocked(f"{doc.file_name}: fix the errors first")
    today = today or date.today()

    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = TITLE
    header = [
        ("DocNo", doc.extracted.document_no),
        ("Date", today),
        ("DebtorCode", doc.debtor_code),   # NewCode of the matched branch; blank if not found
        ("Description", DESCRIPTION),
        ("BranchCode", doc.branch_code),   # from CUSTOMER Mapping; blank if not found
        ("CollectBefore", today + timedelta(days=COLLECT_DAYS)),
    ]
    for row, (label, value) in enumerate(header, start=3):
        ws.cell(row=row, column=1, value=label)
        cell = ws.cell(row=row, column=2, value=value)
        if isinstance(value, date):
            cell.number_format = DATE_FORMAT

    for col, label in enumerate(["ItemCode", "UOM", "Qty"], start=1):
        ws.cell(row=FIRST_LINE_ROW - 1, column=col, value=label)
    rows = [r for ml in doc.lines for r in ml.export_rows()]   # bundles become several rows
    for i, (item_code, qty) in enumerate(rows):
        r = FIRST_LINE_ROW + i
        code = ws.cell(row=r, column=1, value=item_code)
        code.number_format = "@"  # keep codes like "16 025" as text
        # column B (UOM) left blank: not used for now
        ws.cell(row=r, column=3, value=_qty(qty))

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_file_name(doc: ProcessedReturn) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in doc.extracted.document_no)
    return f"{safe}.xlsx"


def build_zip(docs: list[ProcessedReturn], today: date | None = None) -> bytes:
    """Several returns at once: one Excel each, bundled in a zip."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in docs:
            z.writestr(export_file_name(d), build_workbook(d, today))
    return buf.getvalue()
