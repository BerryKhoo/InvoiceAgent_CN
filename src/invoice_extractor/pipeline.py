"""Run extract -> identify customer -> map -> validate for one PDF."""
import hashlib
from dataclasses import dataclass
from typing import Callable

from .extraction import extract_return
from .mapping import Customer, MappingRepository, map_lines
from .models import Issue, ProcessedReturn, Severity
from .validation import check_duplicate, check_extraction, check_mapping


@dataclass
class Services:
    mapping: MappingRepository
    identify_customer: Callable[[str], Customer | None]  # customer name on PDF -> Customer
    is_duplicate: Callable[[str, str], bool]            # (customer_key, document_no)


def process_pdf(file_name: str, pdf_bytes: bytes, svc: Services,
                customer: Customer | None = None) -> ProcessedReturn:
    """customer: pass it if the user picked one on upload (enables layout notes)."""
    extracted = extract_return(pdf_bytes, customer.layout_notes if customer else None)
    customer = customer or svc.identify_customer(extracted.customer_name)

    issues = check_extraction(extracted)
    if customer is None:
        lines = []
        issues.append(Issue(severity=Severity.ERROR, code="CUSTOMER_UNKNOWN",
                            message=f"Unknown customer '{extracted.customer_name}'"))
    else:
        lines = map_lines(extracted.lines, customer, svc.mapping)
        issues += check_mapping(lines)
        issues += check_duplicate(customer.key, extracted.document_no, svc.is_duplicate)

    return ProcessedReturn(
        pdf_sha256=hashlib.sha256(pdf_bytes).hexdigest(), file_name=file_name,
        customer_key=customer.key if customer else None,
        extracted=extracted, lines=lines, issues=issues,
    )
