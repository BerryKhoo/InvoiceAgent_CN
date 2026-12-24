"""Checks run after extraction and mapping. Errors block export; warnings need a look.

Cost and totals are not exported, but we use them to catch misread numbers.
"""
from decimal import Decimal
from typing import Callable

from .config import settings
from .models import ExtractedReturn, Issue, MappedLine, MatchSource, Severity

TOL = Decimal(settings.amount_tolerance)


def _close(a: Decimal, b: Decimal, tol: Decimal = TOL) -> bool:
    return abs(a - b) <= tol


def check_extraction(doc: ExtractedReturn) -> list[Issue]:
    issues: list[Issue] = []
    if not doc.lines:
        issues.append(Issue(severity=Severity.ERROR, code="NO_LINES", message="No item lines found"))
    for l in doc.lines:
        if l.quantity <= 0:
            issues.append(Issue(severity=Severity.ERROR, code="BAD_QTY", line_no=l.line_no,
                                message=f"Quantity {l.quantity} is not positive"))
        if l.unit_cost is not None and l.line_total is not None:
            if not _close(l.quantity * l.unit_cost, l.line_total):
                issues.append(Issue(severity=Severity.ERROR, code="LINE_TOTAL_MISMATCH", line_no=l.line_no,
                                    message=f"{l.quantity} × {l.unit_cost} ≠ {l.line_total}"))
    if doc.total_quantity is not None:
        qty = sum((l.quantity for l in doc.lines), Decimal("0"))
        if qty != doc.total_quantity:
            issues.append(Issue(severity=Severity.ERROR, code="TOTAL_QTY_MISMATCH",
                                message=f"Lines add up to qty {qty}, document says {doc.total_quantity}"))
    if doc.total_amount is not None and all(l.line_total is not None for l in doc.lines):
        amt = sum((l.line_total for l in doc.lines), Decimal("0"))
        if not _close(amt, doc.total_amount, TOL * max(len(doc.lines), 1)):
            issues.append(Issue(severity=Severity.ERROR, code="TOTAL_AMOUNT_MISMATCH",
                                message=f"Lines add up to {amt}, document says {doc.total_amount}"))
    return issues


def check_mapping(lines: list[MappedLine]) -> list[Issue]:
    issues: list[Issue] = []
    for ml in lines:
        n = ml.source.line_no
        if ml.match == MatchSource.NONE:
            issues.append(Issue(severity=Severity.ERROR, code="ITEM_NOT_MAPPED", line_no=n,
                                message=f"No item code for '{ml.source.description}'"))
        elif ml.match == MatchSource.SUGGESTED:
            issues.append(Issue(severity=Severity.ERROR, code="ITEM_NEEDS_CONFIRMATION", line_no=n,
                                message=_suggestion_text(ml)))
        if ml.parts and ml.is_kit and ml.match != MatchSource.SUGGESTED:
            issues.append(Issue(severity=Severity.WARNING, code="KIT_SPLIT", line_no=n,
                                message=f"'{ml.source.description}' × {ml.quantity} exported as "
                                        + ", ".join(f"{c} × {q.normalize():f}" for c, q in ml.export_rows())))
    return issues


def _suggestion_text(ml: MappedLine) -> str:
    score = f" ({ml.match_score:.0f}% match)" if ml.match_score and ml.match_score < 100 else ""
    others = f"; other candidates: {', '.join(ml.alternatives)}" if ml.alternatives else ""
    return f"Suggested {ml.item_code}{score}{others}. Please confirm"


def check_duplicate(customer_key: str | None, document_no: str,
                    seen_before: Callable[[str, str], str | None]) -> list[Issue]:
    """seen_before returns why it's a duplicate (e.g. 'exported on 21/12/2026 by Ali'), or None."""
    reason = seen_before(customer_key, document_no) if customer_key else None
    if reason:
        return [Issue(severity=Severity.ERROR, code="DUPLICATE",
                      message=f"Return {document_no} {reason}")]
    return []


def check_branch(found) -> list[Issue]:
    """Warnings only: a missing branch leaves BranchCode (and DebtorCode, unless fixed) blank."""
    issues = []
    if not found.branch_code and found.problem:
        blank = "BranchCode left blank" if found.debtor_code else "BranchCode and DebtorCode left blank"
        issues.append(Issue(severity=Severity.WARNING, code="BRANCH_NOT_FOUND", message=f"{found.problem}. {blank}."))
    if found.match_note:
        issues.append(Issue(severity=Severity.WARNING, code="BRANCH_PARTIAL_MATCH", message=found.match_note))
    if found.debtor_note:
        issues.append(Issue(severity=Severity.WARNING, code="DEBTOR_CODE_CHECK", message=found.debtor_note))
    return issues
