from openpyxl import Workbook

from invoice_extractor.mapping import Customer
from invoice_extractor.mapping_excel import ExcelMappingRepository

A = Customer("A", "Mart A", code_column="A Code", name_columns=["A Name"])
B = Customer("B", "Mart B", match_by="name")


def make_workbook(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Product Mapping"
    ws.append(["PRODUCT MASTER MAINTENANCE"])
    ws.append(["notes"])
    ws.append(["Sku Code", "A Code", "A Name", "Sku Code2"])
    ws.append(["10 001", 2029, "MART A RICE 1KG", "10 001"])      # leading zeros lost in Excel
    ws.append([None, "3030", "MART A OATS", "10 002"])            # Sku Code empty -> Sku Code2
    ws.append(["NIL", "4040", "MART A OLD ITEM", "DISCON"])        # no usable item code
    ws.append(["10 003", "NIL", "#N/A", "10 003"])                 # no code for customer A
    wb.save(path)


def test_loads_codes_names_and_sku_fallback(tmp_path):
    p = tmp_path / "m.xlsx"
    make_workbook(p)
    repo = ExcelMappingRepository(p, [A, B])
    assert [e.item_code for e in repo.by_code(A, "002029")] == ["10 001"]
    assert [e.item_code for e in repo.by_code(A, "3030")] == ["10 002"]
    assert repo.by_code(A, "4040") == []
    assert [e.item_code for e in repo.by_name(A, "mart a rice 1 kg")] == ["10 001"]
    assert repo.skipped_no_sku == 1
    assert repo.entries_for(B) == []


def test_extra_names(tmp_path):
    p = tmp_path / "m.xlsx"
    make_workbook(p)
    repo = ExcelMappingRepository(p, [A, B])
    repo.add_names(B, [("PURE OATS", "10 002")])
    assert [e.item_code for e in repo.by_name(B, "PURE OATS")] == ["10 002"]
