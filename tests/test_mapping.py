from helpers import REPO, line

from invoice_extractor.mapping import Customer, map_line, normalise_name
from invoice_extractor.models import MatchSource

BY_CODE = Customer("SAMPLE", "Sample Mart", "code")
BY_NAME = Customer("OTHER", "Other Mart", "name")


def test_match_by_customer_code():
    ml = map_line(line(1, "000111", "anything", "1"), BY_CODE, REPO)
    assert (ml.match, ml.item_code, ml.uom) == (MatchSource.CODE, "10 001", "BOX")


def test_our_article_code_wins():
    ml = map_line(line(1, "999", "x", "1", article="10 002"), BY_CODE, REPO)
    assert (ml.match, ml.item_code, ml.uom) == (MatchSource.CODE, "10 002", "BOX")


def test_name_customer_ignores_codes_and_matches_spacing_variants():
    ml = map_line(line(1, "000222", "SAMPLE ORGANIC BROWN RICE1KG*1", "1"), BY_NAME, REPO)
    assert (ml.match, ml.item_code) == (MatchSource.NAME, "10 001")


def test_similar_name_is_only_a_suggestion():
    ml = map_line(line(1, None, "SAMPLE ORGANIC BROWN RICE 1 KG", "1"), BY_NAME, REPO)
    assert ml.match == MatchSource.SUGGESTED


def test_unknown_item():
    ml = map_line(line(1, "555", "OFFICE CHAIR", "1"), BY_CODE, REPO)
    assert ml.match == MatchSource.NONE and ml.item_code is None


def test_normalise_name():
    assert normalise_name("Rice1KG*1") == normalise_name("RICE 1KG *1") == "RICE1KG1"
