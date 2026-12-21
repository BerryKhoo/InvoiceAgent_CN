"""Branch codes from the CUSTOMER Mapping sheet. Fictional stores only (public repository)."""
import pytest
from helpers import line
from openpyxl import Workbook

from invoice_extractor import extraction
from invoice_extractor.branches import BranchDirectory, branch_key, store_number
from invoice_extractor.mapping import Customer
from invoice_extractor.models import ExtractedReturn
from invoice_extractor.pipeline import Services, process_pdf

BY_NAME = Customer("SAMPLE", "Sample Mart", aliases=["SAMPLE MART"],
                   branch_groups=["SAMPLEMART", "SAMPLE"], branch_match_by="name")
BY_STORE = Customer("STORES", "Store Co", aliases=["STORE CO"],
                    branch_groups=["STORECO", "STORECO WELL"], branch_match_by="store_code")
NO_BRANCH = Customer("PLAIN", "Plain Shop", aliases=["PLAIN SHOP"])

ROWS = [
    # Control Account, Group, BO Alternative Code, StoreCode, Code, NewCode, Branch Code
    ("SM 001", "SAMPLEMART", "SAMPLE MART SDN BHD(000001-X)NORTHGATE", None, "S1", "XX 001", "XX 001-001"),
    ("SM 001", "SAMPLEMART", "SAMPLE MART SDN BHD(000001-X) - 2 HILLSIDE", None, "S2", "XX 001", "XX 001-002"),
    (None, "SAMPLE", "SAMPLE MART SDN BHD @ RIVER PARK", None, None, None, "XX 001-003"),
    (None, "SAMPLEMART ", "SAMPLE MART SDN BHD @ CLOSED STORE", None, "-", "#N/A", "#N/A"),   # skipped
    (None, "SAMPLEMART", "SAMPLE MART (M) SDN BHD", None, None, None, "XX 001-008"),          # both key to
    (None, "SAMPLEMART", "OTHER (M) SDN BHD", None, None, None, "XX 001-009"),                # 'SDNBHD'
    ("SC 002", "STORECO", "STORECO EASTFIELD", 1234, "E1", "XX 002", "XX 002-001"),
    ("SC 002", "STORECO WELL", "WELL WESTFIELD", "0567", "W1", "XX 002", "XX 002-002"),
    ("OT 003", "OTHERCO", "OTHER EASTFIELD", 1234, "O1", "XX 003", "XX 003-001"),             # same number
    (None, "STORECO", "STORECO SOUTHFIELD", 2222, None, "XX 009", "XX 002-003"),             # NewCode typo?
]


@pytest.fixture
def directory(tmp_path):
    wb = Workbook()
    wb.active.title = "Product Mapping"
    ws = wb.create_sheet("CUSTOMER Mapping")
    ws.append(["Control Account", "Group", "BO Alternative Code", "StoreCode", "Code", "NewCode",
               "Branch Code", "Company Name in Autocount"])
    for r in ROWS:
        ws.append(list(r))
    path = tmp_path / "mapping.xlsx"
    wb.save(path)
    return BranchDirectory.from_excel(path)


def test_branch_key_and_store_number():
    assert branch_key("SAMPLE MART SDN BHD(000001-X)NORTHGATE") == "NORTHGATE"
    assert branch_key("SAMPLE MART SDN BHD(000001-X) - 2 HILLSIDE") == "2HILLSIDE"
    assert branch_key("SAMPLE MART SDN BHD @ RIVER PARK") == "RIVERPARK"
    assert branch_key("2 Hillside") == "2HILLSIDE"
    assert store_number("STORE 01234 EF") == "1234"
    assert store_number("EASTFIELD") is None


def test_loads_rows_with_a_branch_code_only(directory):
    assert len(directory.branches) == 9
    assert {b.branch_code for b in directory.for_customer(BY_NAME)} == \
           {"XX 001-001", "XX 001-002", "XX 001-003", "XX 001-008", "XX 001-009"}


@pytest.mark.parametrize("printed, code", [
    ("NORTHGATE", "XX 001-001"),
    ("SAMPLE MART SDN BHD(000001-X)NORTHGATE", "XX 001-001"),   # whole header line
    ("2 Hillside", "XX 001-002"),
    ("River Park", "XX 001-003"),
])
def test_match_by_name(directory, printed, code):
    assert directory.find(BY_NAME, printed).branch_code == code


def test_name_not_found_mentions_closest(directory):
    m = directory.find(BY_NAME, "RIVER PARKS")
    assert m.branch_code is None
    assert "not found" in m.problem and "RIVER PARK (XX 001-003)" in m.problem


def test_ambiguous_name_is_not_filled(directory):
    m = directory.find(BY_NAME, "SDN BHD")
    assert m.branch_code is None and "several" in m.problem


def test_match_by_store_code_only_in_own_groups(directory):
    assert directory.find(BY_STORE, "STORE 1234 EF").branch_code == "XX 002-001"   # not OTHERCO's 1234
    assert directory.find(BY_STORE, "STORE 567 WF").branch_code == "XX 002-002"    # leading zero in sheet
    m = directory.find(BY_STORE, "STORE 9999")
    assert m.branch_code is None and "store 9999 not found" in m.problem


def test_customer_without_branch_matching(directory):
    m = directory.find(NO_BRANCH, "ANYWHERE")
    assert (m.branch_code, m.problem) == (None, None)


def test_missing_column_is_reported(tmp_path):
    wb = Workbook()
    wb.active.title = "CUSTOMER Mapping"
    wb.active.append(["Group", "BO Alternative Code"])
    wb.save(tmp_path / "m.xlsx")
    with pytest.raises(ValueError, match="StoreCode"):
        BranchDirectory.from_excel(tmp_path / "m.xlsx")


def _run(monkeypatch, directory, branch):
    from helpers import REPO
    ret = ExtractedReturn(customer_name="SAMPLE MART SDN BHD", branch_name=branch, document_no="GR-1",
                          return_date=None, supplier_code_on_doc=None, lines=[line(1, "111", "x", "1")])
    monkeypatch.setattr(extraction, "extract_returns",
                        lambda pdf: extraction.ExtractionResult(returns=[ret], model="m"))
    svc = Services(mapping=REPO, is_duplicate=lambda k, d: None, branches=directory,
                   identify_customer=lambda name: BY_NAME)
    (p,) = process_pdf("a.pdf", b"%PDF", svc)
    return p


def test_pipeline_fills_branch_code(monkeypatch, directory):
    p = _run(monkeypatch, directory, "NORTHGATE")
    assert p.branch_code == "XX 001-001" and not p.issues


def test_pipeline_unknown_branch_is_a_warning_only(monkeypatch, directory):
    p = _run(monkeypatch, directory, "NOWHERE")
    assert p.branch_code is None and not p.has_errors
    assert [i.code for i in p.issues] == ["BRANCH_NOT_FOUND"]


def test_debtor_code_from_newcode(directory):
    m = directory.find(BY_NAME, "NORTHGATE")
    assert (m.debtor_code, m.branch_code, m.debtor_note) == ("XX 001", "XX 001-001", None)


def test_debtor_code_falls_back_to_branch_code_prefix(directory):
    m = directory.find(BY_NAME, "RIVER PARK")              # NewCode empty in the sheet
    assert (m.debtor_code, m.branch_code) == ("XX 001", "XX 001-003")
    assert "NewCode is empty" in m.debtor_note


def test_debtor_code_mismatch_uses_newcode_and_warns(directory):
    m = directory.find(BY_STORE, "STORE 2222")
    assert (m.debtor_code, m.branch_code) == ("XX 009", "XX 002-003")
    assert "doesn't match" in m.debtor_note


def test_no_branch_means_no_debtor(directory):
    m = directory.find(BY_NAME, "NOWHERE")
    assert (m.debtor_code, m.branch_code) == (None, None)


def test_pipeline_fills_debtor_code_and_warns_on_fallback(monkeypatch, directory):
    p = _run(monkeypatch, directory, "NORTHGATE")
    assert p.debtor_code == "XX 001"
    p = _run(monkeypatch, directory, "RIVER PARK")
    assert p.debtor_code == "XX 001" and not p.has_errors
    assert [i.code for i in p.issues] == ["DEBTOR_CODE_CHECK"]
