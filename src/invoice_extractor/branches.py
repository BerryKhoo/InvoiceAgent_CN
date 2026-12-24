"""Customer's store -> our AutoCount branch and debtor code.

Sources: the "CUSTOMER Mapping" sheet (Trendcell, AEON, TFP) and, for Beacon Mart, the
"Branch" sheet of BEACON_XLSX (OutletName -> RCBranch, loaded as group "BEACON").

The sheet (in the same MAPPING_XLSX workbook as the product mapping, header row 1) has one
row per store: Group, BO Alternative Code (the store name as the customer prints it),
StoreCode (AEON's store number), NewCode (our debtor code, e.g. "XX 123") and Branch Code
(e.g. "XX 123-001").

Each customer says which Group values are theirs and how to match (Customer.branch_match_by):
- "store_code": the first number in the branch printed on the PDF ("STORE 1234 XX" -> 1234).
  Store numbers repeat across customers, so only the customer's own groups are searched.
- "name": the branch part of the printed name ("TRENDCELL SDN BHD(...)INTERMARK" -> INTERMARK,
  "TFP RETAIL SDN BHD @ IOI MALL PUCHONG" -> IOI MALL PUCHONG), ignoring spaces and punctuation.
  The customer's own name words (its aliases, e.g. BEACON MART) are ignored on both sides.
  If no name matches exactly, a sheet name whose words ALL appear in the printed branch is used
  ("BEACON MART - YULEK" for "BEACON MART YULEK TAMAN CHERAS"); the longest such name wins, and
  a warning asks someone to check. Anything else (typos, other spellings) is never filled: it
  stays blank and the closest name is only mentioned in a warning.

DebtorCode comes from the matched row's NewCode. If NewCode is empty, it is taken from the
branch code (the part before the last '-'); a warning says so, and also when the two disagree.
A customer with Customer.fixed_debtor_code (Beacon Mart) always gets that code instead.
"""
import re
from dataclasses import dataclass, replace
from pathlib import Path

from openpyxl import load_workbook
from rapidfuzz import fuzz, process

from .mapping import Customer, normalise_code, normalise_name

SHEET = "CUSTOMER Mapping"
COLUMNS = {"group": "Group", "name": "BO Alternative Code", "store_code": "StoreCode",
           "debtor_code": "NewCode", "branch_code": "Branch Code"}
_EMPTY = {"", "-", "#N/A", "N/A", "NIL", "NONE"}
SUGGEST_THRESHOLD = 70


@dataclass(frozen=True)
class Branch:
    group: str              # upper case, e.g. "JAYAGROCER"
    name: str               # as printed by the customer (BO Alternative Code)
    store_code: str | None  # normalised (no leading zeros)
    branch_code: str        # our AutoCount branch code
    debtor_code: str | None = None   # NewCode: our AutoCount debtor code
    source: str = SHEET              # where the row came from, for messages


@dataclass(frozen=True)
class BranchMatch:
    branch_code: str | None
    branch: Branch | None = None
    problem: str | None = None      # why nothing was filled in (for the warning)
    debtor_code: str | None = None
    debtor_note: str | None = None  # how the debtor code was decided, when worth checking
    match_note: str | None = None   # matched on part of the name: worth checking


def debtor_for(branch: Branch) -> tuple[str | None, str | None]:
    """(debtor code, note). NewCode first; otherwise the branch code before its last '-'."""
    prefix = branch.branch_code.rsplit("-", 1)[0].strip() if "-" in branch.branch_code else None
    if branch.debtor_code:
        if prefix and prefix != branch.debtor_code:
            return branch.debtor_code, (f"DebtorCode {branch.debtor_code} (NewCode) doesn't match branch code "
                                        f"{branch.branch_code} in {SHEET}; please check the sheet")
        return branch.debtor_code, None
    if prefix:
        return prefix, f"NewCode is empty for this branch in {SHEET}; DebtorCode {prefix} taken from the branch code"
    return None, f"NewCode is empty for this branch in {SHEET}; DebtorCode left blank"


def branch_words(name: str | None, customer: Customer) -> list[str]:
    """Words of the branch part of a printed name, without the customer's own name words.
    The branch part is the text after '@', else after the last ')'; the whole name if that is empty."""
    own = {w for a in customer.aliases for w in re.findall(r"[A-Z0-9]+", a.upper())}
    words = lambda s: [w for w in re.findall(r"[A-Z0-9]+", s.upper()) if w not in own]
    s = str(name or "")
    part = s.split("@", 1)[1] if "@" in s else s.rsplit(")", 1)[1] if ")" in s else s
    return words(part) or words(s)


def store_number(text: str | None) -> str | None:
    m = re.search(r"\d+", str(text or ""))
    return normalise_code(m.group()) if m else None


def _clean(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return None if s.upper() in _EMPTY else s


class BranchDirectory:
    def __init__(self, branches: list[Branch]):
        self.branches = branches

    @classmethod
    def from_excel(cls, path: str | Path, sheet: str = SHEET) -> "BranchDirectory":
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet not in wb.sheetnames:
                raise ValueError(f"Sheet '{sheet}' not found in {Path(path).name}")
            rows = wb[sheet].iter_rows(values_only=True)
            header = [str(h or "").strip().lower() for h in next(rows)]
            col = {}
            for key, title in COLUMNS.items():
                if title.lower() not in header:
                    raise ValueError(f"Column '{title}' not found in sheet '{sheet}'")
                col[key] = header.index(title.lower())
            branches = []
            for r in rows:
                get = lambda k: _clean(r[col[k]]) if col[k] < len(r) else None
                code, group = get("branch_code"), get("group")
                if code and group:
                    sc = get("store_code")
                    branches.append(Branch(group=group.upper(), name=get("name") or "",
                                           store_code=normalise_code(sc) if sc else None, branch_code=code,
                                           debtor_code=get("debtor_code")))
        finally:
            wb.close()
        return cls(branches)

    @staticmethod
    def load_sheet(path: str | Path, sheet: str, name_column: str, code_column: str, group: str,
                   label: str) -> list[Branch]:
        """A simple branch list (name -> branch code), e.g. Beacon's "Branch" sheet."""
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            if sheet not in wb.sheetnames:
                raise ValueError(f"Sheet '{sheet}' not found in {Path(path).name}")
            rows = wb[sheet].iter_rows(values_only=True)
            header = [str(h or "").strip().lower() for h in next(rows)]
            for title in (name_column, code_column):
                if title.lower() not in header:
                    raise ValueError(f"Column '{title}' not found in sheet '{sheet}' of {Path(path).name}")
            ni, ci = header.index(name_column.lower()), header.index(code_column.lower())
            out = []
            for r in rows:
                name = _clean(r[ni]) if ni < len(r) else None
                code = _clean(r[ci]) if ci < len(r) else None
                if name and code:
                    out.append(Branch(group=group.upper(), name=name, store_code=None, branch_code=code,
                                      source=label))
        finally:
            wb.close()
        return out

    def add(self, branches: list[Branch]) -> None:
        self.branches.extend(branches)

    def for_customer(self, customer: Customer) -> list[Branch]:
        groups = {g.upper() for g in customer.branch_groups}
        return [b for b in self.branches if b.group in groups]

    def find(self, customer: Customer, branch_on_doc: str | None) -> BranchMatch:
        found = self._find(customer, branch_on_doc)
        if customer.fixed_debtor_code:
            found = replace(found, debtor_code=customer.fixed_debtor_code, debtor_note=None)
        return found

    def _find(self, customer: Customer, branch_on_doc: str | None) -> BranchMatch:
        if not customer.branch_match_by:
            return BranchMatch(None)        # customer has no branch list
        if not branch_on_doc:
            return BranchMatch(None, problem="No branch was read from the document")
        mine = self.for_customer(customer)
        where = mine[0].source if mine else SHEET
        partial = None

        if customer.branch_match_by == "store_code":
            number = store_number(branch_on_doc)
            if not number:
                return BranchMatch(None, problem=f"No store number in '{branch_on_doc}'")
            hits = [b for b in mine if b.store_code == number]
            what = f"store {number}"
        else:
            words = branch_words(branch_on_doc, customer)
            hits = [b for b in mine if "".join(branch_words(b.name, customer)) == "".join(words)]
            what = f"'{branch_on_doc}'"
            if not hits:                    # every word of a sheet name appears in the printed branch
                inside = [b for b in mine if (w := branch_words(b.name, customer)) and set(w) <= set(words)]
                if inside:
                    longest = max(len(set(branch_words(b.name, customer))) for b in inside)
                    hits = [b for b in inside if len(set(branch_words(b.name, customer))) == longest]
                    partial = (f"Branch '{branch_on_doc}' matched '{hits[0].name}' ({hits[0].branch_code}) "
                               f"on part of the name; please check")

        codes = {b.branch_code for b in hits}
        if len(codes) == 1:
            debtor, note = debtor_for(hits[0])
            return BranchMatch(hits[0].branch_code, hits[0], debtor_code=debtor, debtor_note=note,
                               match_note=partial)
        if len(codes) > 1:
            return BranchMatch(None, problem=f"Branch {what} matches several branch codes in {where}: "
                                             f"{', '.join(sorted(codes))}")
        problem = f"Branch {what} not found in {where}"
        if customer.branch_match_by == "name":
            closest = self._closest(mine, branch_on_doc, customer)
            if closest:
                problem += f"; closest: {closest.name} ({closest.branch_code})"
        return BranchMatch(None, problem=problem)

    @staticmethod
    def _closest(branches: list[Branch], branch_on_doc: str, customer: Customer) -> Branch | None:
        choices = {i: " ".join(branch_words(b.name, customer)) for i, b in enumerate(branches)}
        choices = {i: c for i, c in choices.items() if c}
        query = " ".join(branch_words(branch_on_doc, customer)) or normalise_name(branch_on_doc)
        best = process.extractOne(query, choices, scorer=fuzz.token_sort_ratio, score_cutoff=SUGGEST_THRESHOLD)
        return branches[best[2]] if best else None
