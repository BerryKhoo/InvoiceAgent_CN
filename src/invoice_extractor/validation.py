"""Checks run after extraction and mapping. Errors block export; warnings need a look."""
from decimal import Decimal
from typing import Callable

from .config import settings
from .models import ExtractedInvoice, Issue, MappedLine, MatchSource, Severity

TOL = Decimal(settings.amount_tolerance)


def _close(a: Decimal, b: Decimal, tol: Decimal = TOL) -> bool:
    return abs(a - b) <= tol


def check_arithmetic(inv: ExtractedInvoice) -> list[Issue]:
    issues: list[Issue] = []
    for line in inv.lines:
        expected = line.quantity * line.unit_price - (line.discount_amount or 0)
        # Some suppliers print line amounts including tax; accept either.
        with_tax = expected + (line.tax_amount or 0)
        if not (_close(expected, line.line_amount) or _close(with_tax, line.line_amount)):
            issues.append(Issue(
                severity=Severity.ERROR, code="LINE_AMOUNT_MISMATCH", line_no=line.line_no,
                message=f"{line.quantity} × {line.unit_price} does not give {line.line_amount}",
            ))
    lines_sum = sum((l.line_amount for l in inv.lines), Decimal("0"))
    target = inv.subtotal if inv.subtotal is not None else inv.grand_total
    if not _close(lines_sum, target, TOL * max(len(inv.lines), 1)):
        tax = inv.tax_total or Decimal("0")
        if not (inv.subtotal is None and _close(lines_sum + tax, inv.grand_total)):
            issues.append(Issue(
                severity=Severity.ERROR, code="LINES_TOTAL_MISMATCH",
                message=f"Lines add up to {lines_sum}, document says {target}",
            ))
    if inv.subtotal is not None:
        expected_total = inv.subtotal + (inv.tax_total or Decimal("0"))
        if not _close(expected_total, inv.grand_total):
            issues.append(Issue(
                severity=Severity.ERROR, code="GRAND_TOTAL_MISMATCH",
                message=f"Subtotal + tax = {expected_total}, grand total is {inv.grand_total}",
            ))
    return issues


def check_mapping(lines: list[MappedLine]) -> list[Issue]:
    issues: list[Issue] = []
    for ml in lines:
        n = ml.source.line_no
        if ml.match == MatchSource.NONE:
            issues.append(Issue(severity=Severity.ERROR, code="ITEM_NOT_MAPPED", line_no=n,
                                message=f"No item code for '{ml.source.description}'"))
        elif ml.match == MatchSource.FUZZY:
            issues.append(Issue(severity=Severity.WARNING, code="ITEM_FUZZY_MATCH", line_no=n,
                                message=f"Suggested {ml.item_code} ({ml.match_score:.0f}% match), please confirm"))
    return issues


def check_duplicate(supplier_code: str | None, invoice_no: str,
                    is_duplicate: Callable[[str, str], bool]) -> list[Issue]:
    """is_duplicate checks our processing log and AutoCount (see db.py)."""
    if supplier_code and is_duplicate(supplier_code, invoice_no):
        return [Issue(severity=Severity.ERROR, code="DUPLICATE",
                      message=f"Invoice {invoice_no} from {supplier_code} was already processed")]
    return []


def check_master_data(lines: list[MappedLine], item_exists: Callable[[str, str], bool]) -> list[Issue]:
    """item_exists(item_code, uom) is a read-only lookup against AutoCount."""
    return [
        Issue(severity=Severity.ERROR, code="ITEM_NOT_IN_AUTOCOUNT", line_no=ml.source.line_no,
              message=f"{ml.item_code} / {ml.uom} not found in AutoCount")
        for ml in lines
        if ml.item_code and not item_exists(ml.item_code, ml.uom or "")
    ]
