from decimal import Decimal as D

from invoice_extractor.mapping import MappingEntry
from invoice_extractor.models import ExtractedLine, ExtractedReturn

# Fictional data only: this repository is public, never copy real customer documents here.


def line(n, code, desc, qty, cost=None, total=None, article=None):
    return ExtractedLine(line_no=n, customer_product_code=code, supplier_article_code=article,
                         description=desc, uom="1/UNIT", quantity=D(qty),
                         unit_cost=D(cost) if cost else None, line_total=D(total) if total else None)


def doc(lines, total_qty=None, total_amount=None):
    return ExtractedReturn(customer_name="SAMPLE MART SDN BHD", branch_name="CENTRAL",
                           document_no="GR-0001", return_date=None, supplier_code_on_doc="S01",
                           lines=lines, total_quantity=D(total_qty) if total_qty else None,
                           total_amount=D(total_amount) if total_amount else None)


class FakeRepo:
    def __init__(self, entries):
        self.entries = entries

    def by_code(self, customer_key, code):
        return next((e for e in self.entries if e.customer_product_code == code), None)

    def by_name(self, customer_key, normalised_name):
        from invoice_extractor.mapping import normalise_name
        return next((e for e in self.entries
                     if e.customer_description and normalise_name(e.customer_description) == normalised_name), None)

    def entries_for_customer(self, customer_key):
        return self.entries

    def default_uom(self, item_code):
        return next((e.uom for e in self.entries if e.item_code == item_code), None)

    def save_confirmed(self, *a):
        pass


REPO = FakeRepo([
    MappingEntry("000111", "SAMPLE ORGANIC BROWN RICE 1KG *1", "10 001", "BOX"),
    MappingEntry("000222", "SAMPLE ROLLED OATS 500G", "10 002", "BOX"),
])
