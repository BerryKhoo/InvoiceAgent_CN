from decimal import Decimal as D

from invoice_extractor.mapping import MappingEntry, normalise_code, normalise_name
from invoice_extractor.models import ExtractedLine, ExtractedReturn

# Fictional data only: this repository is public, never copy real customer documents here.


def line(n, code, desc, qty, cost=None, total=None, article=None):
    return ExtractedLine(line_no=n, customer_product_code=code, supplier_article_code=article,
                         description=desc, uom="UNIT", quantity=D(qty),
                         unit_cost=D(cost) if cost else None, line_total=D(total) if total else None)


def doc(lines, total_qty=None, total_amount=None):
    return ExtractedReturn(customer_name="SAMPLE MART SDN BHD", branch_name="CENTRAL",
                           document_no="GR-0001", return_date=None, supplier_code_on_doc="S01",
                           lines=lines, total_quantity=D(total_qty) if total_qty else None,
                           total_amount=D(total_amount) if total_amount else None)


class FakeRepo:
    def __init__(self, entries):
        self.entries = entries

    def by_code(self, customer, code):
        return [e for e in self.entries if e.customer_code == normalise_code(code)]

    def by_name(self, customer, name):
        return [e for e in self.entries
                if e.customer_description and normalise_name(e.customer_description) == normalise_name(name)]

    def entries_for(self, customer):
        return self.entries


REPO = FakeRepo([
    MappingEntry.single("111", "SAMPLE ORGANIC BROWN RICE 1KG *1", "10 001"),
    MappingEntry.single("222", "SAMPLE ROLLED OATS 500G", "10 002"),
    MappingEntry.single("333", "SAMPLE HONEY 500G", "10 003"),
    MappingEntry.single("333", "SAMPLE HONEY 500G SQUEEZE", "10 004"),   # same code, two items
])
