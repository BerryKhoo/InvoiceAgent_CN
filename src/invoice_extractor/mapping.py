"""Customer's item -> our AutoCount item code and UOM.

Each customer is matched one of two ways (customer.match_by):
- "code": by the customer's product code (mapping table), the usual case.
- "name": by item description, for customers whose codes we can't map.

Lookup order for a line:
1. Our own article code printed on the document (if any).
2. Mapping table by customer product code   (match_by = "code").
3. Mapping table by normalised description  (both; the only route for "name").
4. Fuzzy description match -> SUGGESTION only. A human confirms it, and the confirmed
   pair is saved to the mapping table, so the same name matches exactly next time.
   This is how name matching "learns".
"""
import re
from dataclasses import dataclass
from typing import Literal, Protocol

from rapidfuzz import fuzz, process

from .config import settings
from .models import ExtractedLine, MappedLine, MatchSource


@dataclass
class Customer:
    key: str                         # our internal key, e.g. "TRENDCELL"
    name: str
    match_by: Literal["code", "name"] = "code"
    layout_notes: str | None = None  # extra extraction hints for this customer's PDF layout


@dataclass
class MappingEntry:
    customer_product_code: str | None
    customer_description: str | None
    item_code: str
    uom: str


class MappingRepository(Protocol):
    def by_code(self, customer_key: str, code: str) -> MappingEntry | None: ...
    def by_name(self, customer_key: str, normalised_name: str) -> MappingEntry | None: ...
    def entries_for_customer(self, customer_key: str) -> list[MappingEntry]: ...
    def default_uom(self, item_code: str) -> str | None: ...
    def save_confirmed(self, customer_key: str, line: MappedLine, confirmed_by: str) -> None: ...


def normalise_name(text: str) -> str:
    """Key for exact name matching: 'RICE1KG*1' and 'RICE 1KG *1' give the same key."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", text.upper()).split())


def map_line(line: ExtractedLine, customer: Customer, repo: MappingRepository) -> MappedLine:
    if line.supplier_article_code:
        code = line.supplier_article_code.strip()
        return MappedLine(source=line, item_code=code, uom=repo.default_uom(code),
                          match=MatchSource.CODE, match_score=100.0)

    if customer.match_by == "code" and line.customer_product_code:
        e = repo.by_code(customer.key, line.customer_product_code.strip())
        if e:
            return MappedLine(source=line, item_code=e.item_code, uom=e.uom,
                              match=MatchSource.CODE, match_score=100.0)

    e = repo.by_name(customer.key, normalise_name(line.description))
    if e:
        return MappedLine(source=line, item_code=e.item_code, uom=e.uom,
                          match=MatchSource.NAME, match_score=100.0)

    return _suggest(line, repo.entries_for_customer(customer.key))


def _suggest(line: ExtractedLine, entries: list[MappingEntry]) -> MappedLine:
    choices = {i: _words(e.customer_description) for i, e in enumerate(entries) if e.customer_description}
    if choices:
        best = process.extractOne(_words(line.description), choices, scorer=fuzz.token_sort_ratio)
        if best and best[1] >= settings.fuzzy_suggest_threshold:
            e = entries[best[2]]
            return MappedLine(source=line, item_code=e.item_code, uom=e.uom,
                              match=MatchSource.SUGGESTED, match_score=best[1])
    return MappedLine(source=line)


def map_lines(lines: list[ExtractedLine], customer: Customer, repo: MappingRepository) -> list[MappedLine]:
    return [map_line(l, customer, repo) for l in lines]
