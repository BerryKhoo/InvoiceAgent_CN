import pytest
from sqlalchemy import create_engine, text

from invoice_extractor.name_lists import UnsafeQuery, load_name_list


def make_db(path):
    url = f"sqlite:///{path}"
    e = create_engine(url)
    with e.begin() as c:
        c.execute(text("CREATE TABLE items (description TEXT, sku TEXT)"))
        c.execute(text("INSERT INTO items VALUES ('SAMPLE OATS 500G', '10 002'), ('NO CODE', NULL)"))
    e.dispose()
    return url


def test_reads_pairs_and_skips_empty(tmp_path):
    url = make_db(tmp_path / "b.db")
    assert load_name_list(url, "SELECT description, sku FROM items") == [("SAMPLE OATS 500G", "10 002")]


@pytest.mark.parametrize("sql", [
    "DELETE FROM items",
    "SELECT 1; DROP TABLE items",
    "UPDATE items SET sku = 'x'",
])
def test_only_single_select_allowed(tmp_path, sql):
    url = make_db(tmp_path / "b.db")
    with pytest.raises(UnsafeQuery):
        load_name_list(url, sql)
