from dataclasses import dataclass
from decimal import Decimal as D

from invoice_extractor.mapping import map_line
from invoice_extractor.models import ExtractedLine, MatchSource


@dataclass
class Row:
    supplier_item_code: str
    supplier_description: str | None
    item_code: str
    uom: str
    uom_factor: D


class FakeRepo:
    def __init__(self, rows):
        self.rows = rows

    def find(self, supplier_code, code):
        return next((r for r in self.rows if r.supplier_item_code == code), None)

    def entries_for_supplier(self, supplier_code):
        return self.rows

    def save_confirmed(self, *a):
        pass


REPO = FakeRepo([Row("A100", "Mineral Water 500ml x 24", "WTR-500", "PCS", D("24"))])


def line(code, desc):
    return ExtractedLine(line_no=1, supplier_item_code=code, description=desc,
                         quantity=D("2"), uom="CTN", unit_price=D("12"), line_amount=D("24"))


def test_exact_match_applies_uom_factor():
    ml = map_line(line("A100", "whatever"), "SUP1", REPO)
    assert ml.match == MatchSource.EXACT and ml.item_code == "WTR-500"
    assert ml.quantity == D("48")


def test_fuzzy_match_is_only_a_suggestion():
    ml = map_line(line("ZZZ", "Mineral Water 500ml x24"), "SUP1", REPO)
    assert ml.match == MatchSource.FUZZY


def test_no_match():
    ml = map_line(line("ZZZ", "Office chair"), "SUP1", REPO)
    assert ml.match == MatchSource.NONE and ml.item_code is None
