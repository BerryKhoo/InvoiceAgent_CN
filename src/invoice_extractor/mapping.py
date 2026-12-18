"""Supplier item code -> AutoCount item code, UOM and conversion factor.

Lookup order: exact match on (supplier_code, supplier_item_code) in the mapping table,
then a fuzzy match on description as a *suggestion* for the reviewer.
"""
from decimal import Decimal
from typing import Protocol

from rapidfuzz import fuzz, process

from .config import settings
from .models import ExtractedLine, MappedLine, MatchSource


class MappingEntry(Protocol):
    supplier_item_code: str
    supplier_description: str | None
    item_code: str
    uom: str
    uom_factor: Decimal


class MappingRepository(Protocol):
    def find(self, supplier_code: str, supplier_item_code: str) -> MappingEntry | None: ...
    def entries_for_supplier(self, supplier_code: str) -> list[MappingEntry]: ...
    def save_confirmed(self, supplier_code: str, line: MappedLine, confirmed_by: str) -> None: ...


def map_line(line: ExtractedLine, supplier_code: str, repo: MappingRepository) -> MappedLine:
    if line.supplier_item_code:
        entry = repo.find(supplier_code, line.supplier_item_code)
        if entry:
            return MappedLine(
                source=line, item_code=entry.item_code, uom=entry.uom,
                uom_factor=entry.uom_factor, match=MatchSource.EXACT, match_score=100.0,
            )
    return _fuzzy_suggest(line, repo.entries_for_supplier(supplier_code))


def _fuzzy_suggest(line: ExtractedLine, entries: list[MappingEntry]) -> MappedLine:
    candidates = {i: e.supplier_description for i, e in enumerate(entries) if e.supplier_description}
    if candidates:
        best = process.extractOne(line.description, candidates, scorer=fuzz.token_sort_ratio)
        if best and best[1] >= settings.fuzzy_suggest_threshold:
            entry = entries[best[2]]
            return MappedLine(
                source=line, item_code=entry.item_code, uom=entry.uom,
                uom_factor=entry.uom_factor, match=MatchSource.FUZZY, match_score=best[1],
            )
    return MappedLine(source=line)


def map_lines(lines: list[ExtractedLine], supplier_code: str, repo: MappingRepository) -> list[MappedLine]:
    return [map_line(l, supplier_code, repo) for l in lines]
