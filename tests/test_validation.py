from datetime import date
from decimal import Decimal as D

from invoice_extractor.models import DocType, ExtractedInvoice, ExtractedLine
from invoice_extractor.validation import check_arithmetic


def make_invoice(lines, subtotal=None, tax=None, total=None):
    return ExtractedInvoice(
        doc_type=DocType.INVOICE, supplier_name="ACME", supplier_invoice_no="INV-1",
        invoice_date=date(2026, 12, 1), currency="MYR", lines=lines,
        subtotal=subtotal, tax_total=tax, grand_total=total,
    )


def line(n, qty, price, amount):
    return ExtractedLine(line_no=n, supplier_item_code=f"S{n}", description=f"Item {n}",
                         quantity=D(qty), uom="PCS", unit_price=D(price), line_amount=D(amount))


def test_clean_invoice_has_no_issues():
    inv = make_invoice([line(1, "2", "10.00", "20.00"), line(2, "1", "5.50", "5.50")],
                       subtotal=D("25.50"), tax=D("2.04"), total=D("27.54"))
    assert check_arithmetic(inv) == []


def test_line_amount_mismatch_is_flagged():
    inv = make_invoice([line(1, "2", "10.00", "21.00")], subtotal=D("21.00"), total=D("21.00"))
    codes = [i.code for i in check_arithmetic(inv)]
    assert codes == ["LINE_AMOUNT_MISMATCH"]


def test_lines_not_adding_up_is_flagged():
    inv = make_invoice([line(1, "1", "10.00", "10.00")], subtotal=D("15.00"), total=D("15.00"))
    assert "LINES_TOTAL_MISMATCH" in [i.code for i in check_arithmetic(inv)]


def test_grand_total_mismatch_is_flagged():
    inv = make_invoice([line(1, "1", "10.00", "10.00")], subtotal=D("10.00"), tax=D("0.80"), total=D("11.00"))
    assert "GRAND_TOTAL_MISMATCH" in [i.code for i in check_arithmetic(inv)]
