from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from invoice_extractor.models import ExtractedLine, ExtractedReturn


def line(**kw):
    base = dict(line_no=1, customer_product_code=None, supplier_article_code=None,
                description="X", uom="UNIT", quantity="1")
    return ExtractedLine(**(base | kw))


@pytest.mark.parametrize("printed, value", [
    ("4,305.00", D("4305.00")),
    ("29,429.44", D("29429.44")),
    ("RM 12.50", D("12.50")),
    (" 105.0000 ", D("105.0000")),
    ("(1.50)", D("-1.50")),
    (88.44, D("88.44")),
])
def test_numbers_as_printed(printed, value):
    assert line(line_total=printed).line_total == value


def test_dash_means_no_value():
    assert line(unit_cost="-").unit_cost is None


def test_quantity_still_required():
    with pytest.raises(ValidationError):
        line(quantity="-")


def test_full_reply_with_separators_parses():
    doc = ExtractedReturn.model_validate_json('''{
      "customer_name": "SAMPLE MART", "branch_name": null, "document_no": "GR-1",
      "return_date": "2026-12-08", "supplier_code_on_doc": null,
      "lines": [{"line_no": 1, "customer_product_code": null, "supplier_article_code": null,
                 "description": "X", "uom": "UNIT", "quantity": "105.0000",
                 "unit_cost": "41.00", "line_total": "4,305.00"}],
      "total_quantity": null, "total_amount": "4,305.00"}''')
    assert doc.total_amount == D("4305.00") and doc.lines[0].line_total == D("4305.00")
