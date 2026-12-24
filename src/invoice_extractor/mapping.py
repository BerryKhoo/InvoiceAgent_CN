"""Customer's item -> our AutoCount item code.

Each customer is matched one of two ways (Customer.match_by):
- "code": by the customer's product code, the usual case.
- "name": by item description, for customers that print no codes (Beacon Mart).

Lookup order for a line:
1. Our own article code printed on the document (if any).
2. Customer product code (match_by = "code"). Leading zeros are ignored, because
   Excel drops them ("002029" on the PDF is 2029 in the mapping).
3. Exact description, ignoring spaces and punctuation.
4. Fuzzy description match -> SUGGESTION only. A human confirms it, and the confirmed
   pair is saved, so the same name matches exactly next time ("learning").
If a code or name points to more than one item code, it is also only a suggestion.
"""
import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

from rapidfuzz import fuzz, process

from .config import settings
from .models import ExtractedLine, MappedLine, MatchSource, Part, describe_parts


@dataclass
class Customer:
    key: str                          # our internal key, e.g. "TRENDCELL"
    name: str
    aliases: list[str] = field(default_factory=list)   # names as printed on their PDFs
    match_by: Literal["code", "name"] = "code"
    code_column: str | None = None    # mapping workbook column with the customer's codes
    name_columns: list[str] = field(default_factory=list)  # columns with the customer's descriptions
    layout_notes: str | None = None   # extraction hints for this customer's PDF layout
    # Branch code lookup in the "CUSTOMER Mapping" sheet (see branches.py)
    branch_groups: list[str] = field(default_factory=list)   # values in its Group column
    branch_match_by: Literal["store_code", "name"] | None = None   # None = leave BranchCode blank
    fixed_debtor_code: str | None = None   # same DebtorCode for every branch, even if the branch isn't found


@dataclass(frozen=True)
class MappingEntry:
    customer_code: str | None         # normalised (see normalise_code)
    customer_description: str | None
    parts: tuple[Part, ...]           # our AutoCount item(s); usually one

    @classmethod
    def single(cls, code: str | None, description: str | None, item_code: str) -> "MappingEntry":
        return cls(code, description, (Part(item_code=item_code),))


class MappingRepository(Protocol):
    def by_code(self, customer: Customer, code: str) -> list[MappingEntry]: ...
    def by_name(self, customer: Customer, name: str) -> list[MappingEntry]: ...
    def entries_for(self, customer: Customer) -> list[MappingEntry]: ...


def normalise_code(code: object) -> str:
    """'002029', 2029 and ' 2029 ' all give '2029'."""
    s = str(code).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s.lstrip("0") or s


def normalise_name(text: str) -> str:
    """Key for exact name matching: 'RICE1KG*1' and 'RICE 1KG *1' give the same key."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", text.upper()).split())


def _distinct(entries: list[MappingEntry]) -> list[tuple[Part, ...]]:
    return list(dict.fromkeys(e.parts for e in entries))


def _from(line: ExtractedLine, entries: list[MappingEntry], how: MatchSource) -> MappedLine | None:
    options = _distinct(entries)
    if len(options) == 1:
        return MappedLine(source=line, parts=list(options[0]), match=how, match_score=100.0)
    if len(options) > 1:
        return MappedLine(source=line, parts=list(options[0]), match=MatchSource.SUGGESTED,
                          alternatives=[describe_parts(o) for o in options[1:]])
    return None


def map_line(line: ExtractedLine, customer: Customer, repo: MappingRepository) -> MappedLine:
    if line.supplier_article_code:
        return MappedLine(source=line, parts=[Part(item_code=line.supplier_article_code.strip())],
                          match=MatchSource.CODE, match_score=100.0)

    if customer.match_by == "code" and line.customer_product_code:
        hit = _from(line, repo.by_code(customer, line.customer_product_code), MatchSource.CODE)
        if hit:
            return hit

    hit = _from(line, repo.by_name(customer, line.description), MatchSource.NAME)
    if hit:
        return hit

    return _suggest(line, repo.entries_for(customer))


def _suggest(line: ExtractedLine, entries: list[MappingEntry]) -> MappedLine:
    choices = {i: _words(e.customer_description) for i, e in enumerate(entries) if e.customer_description}
    if choices:
        found = process.extract(_words(line.description), choices, scorer=fuzz.token_sort_ratio, limit=3)
        found = [f for f in found if f[1] >= settings.fuzzy_suggest_threshold]
        if found:
            options = _distinct([entries[f[2]] for f in found])
            return MappedLine(source=line, parts=list(options[0]), match=MatchSource.SUGGESTED,
                              match_score=found[0][1], alternatives=[describe_parts(o) for o in options[1:]])
    return MappedLine(source=line)


def map_lines(lines: list[ExtractedLine], customer: Customer, repo: MappingRepository) -> list[MappedLine]:
    return [map_line(l, customer, repo) for l in lines]
