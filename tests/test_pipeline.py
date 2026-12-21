from helpers import REPO, line

from invoice_extractor import extraction
from invoice_extractor.models import ExtractedReturn
from invoice_extractor.pipeline import Services, process_pdf


def ret(doc_no, branch, *lines):
    return ExtractedReturn(customer_name="SAMPLE MART SDN BHD", branch_name=branch, document_no=doc_no,
                           return_date=None, supplier_code_on_doc=None, lines=list(lines))


def services():
    from invoice_extractor.mapping import Customer
    sample = Customer("SAMPLE", "Sample Mart", aliases=["SAMPLE MART"])
    return Services(mapping=REPO, is_duplicate=lambda k, d: False,
                    identify_customer=lambda name: sample if "SAMPLE MART" in name else None)


def test_one_pdf_with_three_returns(monkeypatch):
    three = [ret("GR-1", "A", line(1, "111", "x", "1")),
             ret("GR-2", "B", line(1, "222", "y", "2")),
             ret("GR-3", "C", line(1, "111", "x", "3"))]
    monkeypatch.setattr(extraction, "extract_returns", lambda pdf: three)
    results = process_pdf("Report_1.pdf", b"%PDF", services())
    assert [r.extracted.document_no for r in results] == ["GR-1", "GR-2", "GR-3"]
    assert [r.source_label for r in results] == ["Report_1.pdf (1 of 3)", "Report_1.pdf (2 of 3)",
                                                 "Report_1.pdf (3 of 3)"]
    assert len({r.pdf_sha256 for r in results}) == 1
    assert not any(r.has_errors for r in results)


def test_same_return_twice_in_one_pdf_is_a_duplicate(monkeypatch):
    twice = [ret("GR-1", "A", line(1, "111", "x", "1")), ret("GR-1", "A", line(1, "111", "x", "1"))]
    monkeypatch.setattr(extraction, "extract_returns", lambda pdf: twice)
    first, second = process_pdf("dup.pdf", b"%PDF", services())
    assert not first.has_errors
    assert [i.code for i in second.issues] == ["DUPLICATE"]


def test_single_return_label_is_just_the_file_name(monkeypatch):
    monkeypatch.setattr(extraction, "extract_returns", lambda pdf: [ret("GR-9", "A", line(1, "111", "x", "1"))])
    (only,) = process_pdf("one.pdf", b"%PDF", services())
    assert only.source_label == "one.pdf"
