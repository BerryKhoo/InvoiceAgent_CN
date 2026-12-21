from datetime import date
from io import BytesIO

import pytest
from helpers import REPO, doc, line
from openpyxl import load_workbook

from invoice_extractor.export import ExportBlocked, build_workbook
from invoice_extractor.mapping import Customer, map_lines
from invoice_extractor.models import Issue, ProcessedReturn, Severity


def processed(issues=()):
    d = doc([line(1, "000111", "A", "1.000"), line(2, "000222", "B", "3.000")])
    lines = map_lines(d.lines, Customer("SAMPLE", "Sample Mart"), REPO)
    return ProcessedReturn(pdf_sha256="x", file_name="a.pdf", customer_key="SAMPLE",
                           extracted=d, lines=lines, issues=list(issues))


def test_layout_matches_template():
    ws = load_workbook(BytesIO(build_workbook(processed(), today=date(2026, 12, 18)))).active
    assert ws["A1"].value == "AutoCount Accounting Return Request"
    labels = [ws[f"A{r}"].value for r in range(3, 9)]
    assert labels == ["DocNo", "Date", "DebtorCode", "Description", "BranchCode", "CollectBefore"]
    assert ws["B3"].value == "GR-0001"
    assert ws["B4"].value.date() == date(2026, 12, 18)
    assert ws["B5"].value is None and ws["B7"].value is None
    assert ws["B6"].value == "RETURN REQUEST"
    assert ws["B8"].value.date() == date(2027, 1, 1)
    assert [c.value for c in ws[10]] == ["ItemCode", "UOM", "Qty"]
    assert [c.value for c in ws[11]] == ["10 001", None, 1]   # UOM blank for now
    assert [c.value for c in ws[12]] == ["10 002", None, 3]


def test_errors_block_export():
    p = processed([Issue(severity=Severity.ERROR, code="X", message="x")])
    with pytest.raises(ExportBlocked):
        build_workbook(p)


def test_branch_code_filled_when_found():
    p = processed()
    p.branch_code = "XX 001-002"
    ws = load_workbook(BytesIO(build_workbook(p, today=date(2026, 12, 18)))).active
    assert ws["B7"].value == "XX 001-002"
    assert ws["B5"].value is None              # DebtorCode still left to AutoCount
