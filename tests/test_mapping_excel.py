from openpyxl import Workbook

from invoice_extractor.mapping import Customer
from decimal import Decimal as D

from invoice_extractor.mapping_excel import ExcelMappingRepository, load_kit_sheet
from invoice_extractor.models import Part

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
    assert [e.parts[0].item_code for e in repo.by_code(A, "002029")] == ["10 001"]
    assert [e.parts[0].item_code for e in repo.by_code(A, "3030")] == ["10 002"]
    assert repo.by_code(A, "4040") == []
    assert [e.parts[0].item_code for e in repo.by_name(A, "mart a rice 1 kg")] == ["10 001"]
    assert repo.skipped_no_sku == 1
    assert repo.entries_for(B) == []


def test_extra_names(tmp_path):
    p = tmp_path / "m.xlsx"
    make_workbook(p)
    repo = ExcelMappingRepository(p, [A, B])
    repo.add_names(B, [("PURE OATS", "10 002")])
    assert [e.parts[0].item_code for e in repo.by_name(B, "PURE OATS")] == ["10 002"]


def make_kit_workbook(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "ProductKIT"
    ws.append(["SmartSKU", "ItemDesc", "UOM", "RCSKU", "PriceMulti", "QtyMulti", "FOCQtyMulti", "Qty+FocMulti"])
    ws.append(["S-1", "SAMPLE OATS", "UNIT", "10 002", 1, 1, 0, 1])
    ws.append(["S-1-CTN", "SAMPLE OATS (CTN)", "UNIT", "10 002", 1, 6, 0, 6])
    ws.append(["BUN-1", "(BUNDLE) OATS X2 + RICE", "SET", "10 002", 0.67, 2, 0, 2])
    ws.append(["BUN-1", "(BUNDLE) OATS X2 + RICE", "SET", "10 001", 0.33, 1, 0, 1])
    ws.append(["BUN-1", "(BUNDLE) OATS X2 + RICE", "SET", "10 009", 0, 0, 0, 0])   # zero: skipped
    wb.save(path)


def test_kit_sheet_groups_parts(tmp_path):
    p = tmp_path / "k.xlsx"
    make_kit_workbook(p)
    entries = {e.customer_description: e.parts for e in load_kit_sheet(p)}
    assert entries["SAMPLE OATS"] == (Part(item_code="10 002"),)
    assert entries["SAMPLE OATS (CTN)"] == (Part(item_code="10 002", qty_factor=D(6)),)
    assert entries["(BUNDLE) OATS X2 + RICE"] == (Part(item_code="10 002", qty_factor=D(2)),
                                                  Part(item_code="10 001", qty_factor=D(1)))
