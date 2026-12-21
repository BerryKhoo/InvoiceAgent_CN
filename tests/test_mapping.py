from helpers import REPO, line

from invoice_extractor.mapping import Customer, map_line, normalise_code, normalise_name
from invoice_extractor.models import MatchSource

BY_CODE = Customer("SAMPLE", "Sample Mart", match_by="code")
BY_NAME = Customer("OTHER", "Other Mart", match_by="name")


def test_match_by_customer_code_ignoring_leading_zeros():
    ml = map_line(line(1, "000111", "anything", "1"), BY_CODE, REPO)
    assert (ml.match, ml.item_code) == (MatchSource.CODE, "10 001")


def test_our_article_code_wins():
    ml = map_line(line(1, "999", "x", "1", article="10 002"), BY_CODE, REPO)
    assert (ml.match, ml.item_code) == (MatchSource.CODE, "10 002")


def test_code_pointing_to_two_items_needs_confirmation():
    ml = map_line(line(1, "333", "x", "1"), BY_CODE, REPO)
    assert ml.match == MatchSource.SUGGESTED and ml.alternatives == ["10 004"]


def test_name_customer_ignores_codes_and_matches_spacing_variants():
    ml = map_line(line(1, "222", "SAMPLE ORGANIC BROWN RICE1KG*1", "1"), BY_NAME, REPO)
    assert (ml.match, ml.item_code) == (MatchSource.NAME, "10 001")


def test_similar_name_is_only_a_suggestion():
    ml = map_line(line(1, None, "SAMPLE ORGANIC BROWN RICE 1 KG", "1"), BY_NAME, REPO)
    assert ml.match == MatchSource.SUGGESTED and ml.item_code == "10 001"


def test_unknown_item():
    ml = map_line(line(1, "555", "OFFICE CHAIR", "1"), BY_CODE, REPO)
    assert ml.match == MatchSource.NONE and ml.item_code is None


def test_normalise():
    assert normalise_name("Rice1KG*1") == normalise_name("RICE 1KG *1") == "RICE1KG1"
    assert normalise_code("002029") == normalise_code(2029) == normalise_code("2029.0") == "2029"


def test_bundle_exports_each_part():
    from decimal import Decimal as D

    from helpers import FakeRepo

    from invoice_extractor.mapping import MappingEntry
    from invoice_extractor.models import Part
    from invoice_extractor.validation import check_mapping
    repo = FakeRepo([MappingEntry(None, "OATS X2 + RICE", (Part(item_code="10 002", qty_factor=D(2)),
                                                            Part(item_code="10 001")))])
    ml = map_line(line(1, None, "OATS X2 + RICE", "3"), BY_NAME, repo)
    assert ml.match == MatchSource.NAME and ml.item_code == "10 002 ×2 + 10 001"
    assert ml.export_rows() == [("10 002", D(6)), ("10 001", D(3))]
    assert [i.code for i in check_mapping([ml])] == ["KIT_SPLIT"]   # warning only
