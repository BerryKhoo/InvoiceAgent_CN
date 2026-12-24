from datetime import date

from helpers import REPO, doc, line

from invoice_extractor.db import ProcessingLog
from invoice_extractor.export import build_workbook
from invoice_extractor.mapping import Customer, map_lines
from invoice_extractor.models import Issue, ProcessedReturn, Severity


def processed(doc_no="GR-0001", errors=False):
    d = doc([line(1, "000111", "A", "1"), line(2, "000222", "B", "3")])
    d.document_no = doc_no
    issues = [Issue(severity=Severity.ERROR, code="X", message="bad")] if errors else []
    return ProcessedReturn(pdf_sha256="abc", file_name="a.pdf", customer_key="SAMPLE", extracted=d,
                           lines=map_lines(d.lines, Customer("SAMPLE", "Sample"), REPO), issues=issues,
                           model="m", input_tokens=1000, output_tokens=200)


def log(tmp_path):
    return ProcessingLog(f"sqlite:///{tmp_path}/sub/log.db")   # folder is created


def test_record_and_read_back(tmp_path):
    lg = log(tmp_path)
    rid = lg.record_processed(processed(), "Ali")
    (row,) = lg.search()
    assert (row.id, row.processed_by, row.document_no, row.status, row.total_qty, row.exports) == \
           (rid, "Ali", "GR-0001", "ready", "4", 0)
    p, meta = lg.get(rid)
    assert meta["input_tokens"] == 1000
    assert build_workbook(p)          # the stored copy can rebuild the Excel


def test_only_an_export_makes_a_duplicate(tmp_path):
    lg = log(tmp_path)
    rid = lg.record_processed(processed(), "Ali")
    assert lg.already_exported("SAMPLE", "GR-0001") is None      # extracted only: fine to redo
    lg.record_export([rid], "Ali", "excel")
    reason = lg.already_exported("SAMPLE", "GR-0001")
    assert reason.startswith("was already exported on ") and reason.endswith(" by Ali")
    assert lg.already_exported("OTHER", "GR-0001") is None
    shown = lg.already_exported("SAMPLE", "GR-0001", name_of=lambda u: u.upper() + " (display)")
    assert "(display)" in shown
    (row,) = lg.search()
    assert (row.exports, row.last_exported_by) == (1, "Ali")


def test_search_filters(tmp_path):
    lg = log(tmp_path)
    lg.record_processed(processed("GR-1"), "Ali")
    lg.record_processed(processed("GR-2", errors=True), "Mei")
    assert [r.document_no for r in lg.search(user="Mei")] == ["GR-2"]
    assert [r.document_no for r in lg.search(status="ready")] == ["GR-1"]
    assert [r.document_no for r in lg.search(text="gr-2")] == ["GR-2"]
    assert len(lg.search(date_from=date.today(), date_to=date.today())) == 2
    assert lg.search(date_to=date(2000, 1, 1)) == []
    assert lg.users() == ["Ali", "Mei"]


def test_old_database_gets_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)    # a log created before branch_code existed
    con.execute("CREATE TABLE processed_return (id INTEGER PRIMARY KEY, processed_at DATETIME NOT NULL, "
                "processed_by VARCHAR(100) NOT NULL, file_name VARCHAR(260) NOT NULL, pdf_sha256 VARCHAR(64) NOT NULL, "
                "doc_index INTEGER NOT NULL, docs_in_file INTEGER NOT NULL, customer_key VARCHAR(30), "
                "customer_name VARCHAR(200), branch_name VARCHAR(200), document_no VARCHAR(60) NOT NULL, "
                "line_count INTEGER NOT NULL, total_qty VARCHAR(30), status VARCHAR(20) NOT NULL, issues TEXT, "
                "model VARCHAR(60), input_tokens INTEGER, output_tokens INTEGER, data_json TEXT NOT NULL)")
    con.commit()
    con.close()
    lg = ProcessingLog(f"sqlite:///{path}")
    p = processed()
    p.branch_code = "XX 001-001"
    lg.record_processed(p, "ali")
    (row,) = lg.search(text="XX 001")
    assert row.branch_code == "XX 001-001"
