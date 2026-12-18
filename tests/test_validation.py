from helpers import doc, line

from invoice_extractor.validation import check_extraction


def codes(issues):
    return [i.code for i in issues]


def test_clean_return_has_no_issues():
    d = doc([line(1, "000111", "A", "1.000", "10.50", "10.50"),
             line(2, "000222", "B", "3.000", "4.20", "12.60")], total_qty="4.000", total_amount="23.10")
    assert check_extraction(d) == []


def test_line_total_mismatch():
    d = doc([line(1, "000111", "A", "2", "10.00", "21.00")])
    assert codes(check_extraction(d)) == ["LINE_TOTAL_MISMATCH"]


def test_total_qty_mismatch():
    d = doc([line(1, "000111", "A", "1"), line(2, "000222", "B", "1")], total_qty="3")
    assert codes(check_extraction(d)) == ["TOTAL_QTY_MISMATCH"]


def test_total_amount_mismatch():
    d = doc([line(1, "000111", "A", "1", "5.00", "5.00")], total_amount="6.00")
    assert codes(check_extraction(d)) == ["TOTAL_AMOUNT_MISMATCH"]


def test_no_lines():
    assert codes(check_extraction(doc([]))) == ["NO_LINES"]
