"""Run extract -> identify customer -> map -> validate for one PDF (which may hold several returns)."""
import hashlib
from dataclasses import dataclass
from typing import Callable

from . import extraction
from .branches import BranchDirectory
from .customers import identify_customer
from .mapping import Customer, MappingRepository, map_lines
from .models import ExtractedReturn, Issue, ProcessedReturn, Severity
from .validation import check_branch, check_duplicate, check_extraction, check_mapping


@dataclass
class Services:
    mapping: MappingRepository
    is_duplicate: Callable[[str, str], str | None]      # (customer_key, document_no) -> reason, or None
    identify_customer: Callable[[str], Customer | None] = identify_customer
    branches: BranchDirectory | None = None             # None = BranchCode always blank


def process_pdf(file_name: str, pdf_bytes: bytes, svc: Services) -> list[ProcessedReturn]:
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    got = extraction.extract_returns(pdf_bytes)
    results: list[ProcessedReturn] = []
    for n, ex in enumerate(got.returns, start=1):
        result = _process_one(ex, svc, already=results)
        result.pdf_sha256, result.file_name = sha, file_name
        result.doc_index, result.docs_in_file = n, len(got.returns)
        result.model, result.input_tokens, result.output_tokens = got.model, got.input_tokens, got.output_tokens
        results.append(result)
    return results


def _process_one(ex: ExtractedReturn, svc: Services, already: list[ProcessedReturn]) -> ProcessedReturn:
    customer = svc.identify_customer(ex.customer_name)
    issues = check_extraction(ex)
    branch_code = debtor_code = None
    if customer is None:
        lines = []
        issues.append(Issue(severity=Severity.ERROR, code="CUSTOMER_UNKNOWN",
                            message=f"Unknown customer '{ex.customer_name}'"))
    else:
        lines = map_lines(ex.lines, customer, svc.mapping)
        issues += check_mapping(lines)

        def seen(key: str, doc_no: str) -> str | None:   # earlier files/days, or earlier in this PDF
            if any(r.customer_key == key and r.extracted.document_no == doc_no for r in already):
                return "appears twice in this PDF"
            return svc.is_duplicate(key, doc_no)
        issues += check_duplicate(customer.key, ex.document_no, seen)

        if svc.branches is not None:
            found = svc.branches.find(customer, ex.branch_name)
            branch_code, debtor_code = found.branch_code, found.debtor_code
            issues += check_branch(found)

    return ProcessedReturn(pdf_sha256="", file_name="", customer_key=customer.key if customer else None,
                           branch_code=branch_code, debtor_code=debtor_code, extracted=ex, lines=lines, issues=issues)
