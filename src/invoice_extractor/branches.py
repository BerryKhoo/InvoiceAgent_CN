"""Customer's store -> our AutoCount branch code, from the "CUSTOMER Mapping" sheet.

The sheet (in the same MAPPING_XLSX workbook as the product mapping, header row 1) has one
row per store: Group, BO Alternative Code (the store name as the customer prints it),
StoreCode (AEON's store number) and Branch Code (what AutoCount wants, e.g. "XX 123-001").

Each customer says which Group values are theirs and how to match (Customer.branch_match_by):
- "store_code": the first number in the branch printed on the PDF ("STORE 1234 XX" -> 1234).
  Store numbers repeat across customers, so only the customer's own groups are searched.
- "name": the branch part of the printed name ("TRENDCELL SDN BHD(...)INTERMARK" -> INTERMARK,
  "TFP RETAIL SDN BHD @ IOI MALL PUCHONG" -> IOI MALL PUCHONG), ignoring spaces and punctuation.
Only an exact, unambiguous match fills the branch code. Otherwise it stays blank (AutoCount
fills it in) and the closest name is only mentioned in a warning.
"""
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from rapidfuzz import fuzz, process

from .mapping import Customer, normalise_code, normalise_name

SHEET = "CUSTOMER Mapping"
COLUMNS = {"group": "Group", "name": "BO Alternative Code", "store_code": "StoreCode", "branch_code": "Branch Code"}
_EMPTY = {"", "-", "#N/A", "N/A", "NIL", "NONE"}
SUGGEST_THRESHOLD = 70


@dataclass(frozen=True)
class Branch:
    group: str              # upper case, e.g. "JAYAGROCER"
    name: str               # as printed by the customer (BO Alternative Code)
    store_code: str | None  # normalised (no leading zeros)
    branch_code: str        # our AutoCount branch code


@dataclass(frozen=True)
class BranchMatch:
    branch_code: str | None
    branch: Branch | None = None
    problem: str | None = None      # why nothing was filled in (for the warning)


def branch_key(name: str | None) -> str:
    """The branch part of a printed store name, normalised: text after '@', else after the last ')'."""
    s = str(name or "")
    if "@" in s:
        s = s.split("@", 1)[1]
    elif ")" in s:
        s = s.rsplit(")", 1)[1]
    return normalise_name(s)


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
                                           store_code=normalise_code(sc) if sc else None, branch_code=code))
        finally:
            wb.close()
        return cls(branches)

    def for_customer(self, customer: Customer) -> list[Branch]:
        groups = {g.upper() for g in customer.branch_groups}
        return [b for b in self.branches if b.group in groups]

    def find(self, customer: Customer, branch_on_doc: str | None) -> BranchMatch:
        if not customer.branch_match_by:
            return BranchMatch(None)        # e.g. Beacon Mart: not in the sheet
        if not branch_on_doc:
            return BranchMatch(None, problem="No branch was read from the document")
        mine = self.for_customer(customer)

        if customer.branch_match_by == "store_code":
            number = store_number(branch_on_doc)
            if not number:
                return BranchMatch(None, problem=f"No store number in '{branch_on_doc}'")
            hits = [b for b in mine if b.store_code == number]
            what = f"store {number}"
        else:
            key = branch_key(branch_on_doc) or normalise_name(branch_on_doc)
            hits = [b for b in mine if branch_key(b.name) == key]
            what = f"'{branch_on_doc}'"

        codes = {b.branch_code for b in hits}
        if len(codes) == 1:
            return BranchMatch(hits[0].branch_code, hits[0])
        if len(codes) > 1:
            return BranchMatch(None, problem=f"Branch {what} matches several branch codes in {SHEET}: "
                                             f"{', '.join(sorted(codes))}")
        problem = f"Branch {what} not found in {SHEET}"
        if customer.branch_match_by == "name":
            closest = self._closest(mine, branch_on_doc)
            if closest:
                problem += f"; closest: {closest.name} ({closest.branch_code})"
        return BranchMatch(None, problem=problem)

    @staticmethod
    def _closest(branches: list[Branch], branch_on_doc: str) -> Branch | None:
        choices = {i: branch_key(b.name) for i, b in enumerate(branches) if branch_key(b.name)}
        best = process.extractOne(branch_key(branch_on_doc) or normalise_name(branch_on_doc), choices,
                                  scorer=fuzz.ratio, score_cutoff=SUGGEST_THRESHOLD)
        return branches[best[2]] if best else None
