"""Write the AutoCount import Excel file.

BLOCKED on open question 1 and 3 (docs/proposal-review.md): the exact template.
COLUMNS below is a placeholder; replace it with the real template's headers, or
better, load the real template from data/templates/ and fill it.
"""
from io import BytesIO

from openpyxl import Workbook

from .models import ProcessedInvoice

# Placeholder: one row per line, header fields repeated. Confirm against the real template.
COLUMNS = [
    "DocNo", "DocDate", "CreditorCode", "SupplierInvoiceNo", "CurrencyCode",
    "ItemCode", "Description", "UOM", "Qty", "UnitPrice", "Discount", "TaxCode", "SubTotal",
]


class ExportBlocked(Exception):
    pass


def build_workbook(invoices: list[ProcessedInvoice]) -> bytes:
    blocked = [p.file_name for p in invoices if p.has_errors]
    if blocked:
        raise ExportBlocked(f"Fix errors first: {', '.join(blocked)}")
    wb = Workbook()
    ws = wb.active
    ws.title = "Import"
    ws.append(COLUMNS)
    for p in invoices:
        inv = p.extracted
        for ml in p.lines:
            ws.append([
                "<<New>>", inv.invoice_date, p.supplier_code, inv.supplier_invoice_no, inv.currency,
                ml.item_code, ml.source.description, ml.uom, ml.quantity,
                ml.source.unit_price / ml.uom_factor, ml.source.discount_amount,
                None,  # TODO: tax code mapping (open question 4)
                ml.source.line_amount,
            ])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
