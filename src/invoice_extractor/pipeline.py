"""Run extract -> map -> validate for one PDF."""
import hashlib
from dataclasses import dataclass
from typing import Callable

from .extraction import extract_invoice
from .mapping import MappingRepository, map_lines
from .models import Issue, ProcessedInvoice, Severity
from .validation import check_arithmetic, check_duplicate, check_mapping, check_master_data


@dataclass
class Services:
    mapping: MappingRepository
    creditor_code_for: Callable[[str], str | None]
    is_duplicate: Callable[[str, str], bool]   # log OR AutoCount
    item_exists: Callable[[str, str], bool]


def process_pdf(file_name: str, pdf_bytes: bytes, svc: Services) -> ProcessedInvoice:
    extracted = extract_invoice(pdf_bytes)
    supplier_code = svc.creditor_code_for(extracted.supplier_name)
    lines = map_lines(extracted.lines, supplier_code, svc.mapping) if supplier_code else []
    issues = check_arithmetic(extracted)
    if supplier_code is None:
        issues.append(Issue(severity=Severity.ERROR, code="SUPPLIER_UNKNOWN",
                            message=f"No AutoCount creditor for '{extracted.supplier_name}'"))
    issues += check_mapping(lines)
    issues += check_duplicate(supplier_code, extracted.supplier_invoice_no, svc.is_duplicate)
    issues += check_master_data(lines, svc.item_exists)
    return ProcessedInvoice(
        pdf_sha256=hashlib.sha256(pdf_bytes).hexdigest(), file_name=file_name,
        extracted=extracted, supplier_code=supplier_code, lines=lines, issues=issues,
    )
