"""Read the product mapping workbook staff already maintain (e.g. Bulk_Upload_Mapping_B2B).

Sheet "Product Mapping", header row 3. Our item code is "Sku Code"; when that is
empty, "Sku Code2" is the backup. "NIL", "#N/A" and "DISCON" count as empty.
Columns are found by header name, so inserting columns in the workbook is fine.
"""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from .mapping import Customer, MappingEntry, normalise_code, normalise_name
from .models import Part

SHEET = "Product Mapping"
HEADER_ROW = 3
EMPTY = {"", "NIL", "#N/A", "DISCON", "NONE"}


def _clean(v: object) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return None if s.upper() in EMPTY else s


class ExcelMappingRepository:
    def __init__(self, path: str | Path, customers: list[Customer]):
        ws = load_workbook(path, read_only=True, data_only=True)[SHEET]
        rows = ws.iter_rows(min_row=HEADER_ROW, values_only=True)
        header = {str(h).strip(): i for i, h in enumerate(next(rows)) if h is not None}

        def col(name: str) -> int:
            if name not in header:
                raise KeyError(f"Column '{name}' not found in {SHEET!r}; found {sorted(header)}")
            return header[name]

        sku, sku2 = col("Sku Code"), col("Sku Code2")
        self._by_code: dict[tuple[str, str], list[MappingEntry]] = defaultdict(list)
        self._by_name: dict[tuple[str, str], list[MappingEntry]] = defaultdict(list)
        self._all: dict[str, list[MappingEntry]] = defaultdict(list)
        self.skipped_no_sku = 0

        plan = [(c, col(c.code_column) if c.code_column else None, [col(n) for n in c.name_columns])
                for c in customers]
        for row in rows:
            item_code = _clean(row[sku]) or _clean(row[sku2])
            if not item_code:
                self.skipped_no_sku += 1
                continue
            for c, code_i, name_is in plan:
                code = _clean(row[code_i]) if code_i is not None else None
                names = [n for n in (_clean(row[i]) for i in name_is) if n]
                if code:
                    e = MappingEntry.single(normalise_code(code), names[0] if names else None, item_code)
                    self._by_code[(c.key, e.customer_code)].append(e)
                    self._all[c.key].append(e)
                for n in names:
                    e = MappingEntry.single(None, n, item_code)
                    self._by_name[(c.key, normalise_name(n))].append(e)
                    self._all[c.key].append(e)

    def by_code(self, customer: Customer, code: str) -> list[MappingEntry]:
        return self._by_code.get((customer.key, normalise_code(code)), [])

    def by_name(self, customer: Customer, name: str) -> list[MappingEntry]:
        return self._by_name.get((customer.key, normalise_name(name)), [])

    def entries_for(self, customer: Customer) -> list[MappingEntry]:
        return self._all.get(customer.key, [])

    def add_names(self, customer: Customer, pairs: list[tuple[str, str]]) -> None:
        """Extra (customer description, our item code) pairs."""
        self.add_entries(customer, [MappingEntry.single(None, n, code) for n, code in pairs])

    def add_entries(self, customer: Customer, entries: list[MappingEntry]) -> None:
        for e in entries:
            if e.customer_code:
                self._by_code[(customer.key, e.customer_code)].append(e)
            if e.customer_description:
                self._by_name[(customer.key, normalise_name(e.customer_description))].append(e)
            self._all[customer.key].append(e)


def load_kit_sheet(path: str | Path, sheet: str = "ProductKIT") -> list[MappingEntry]:
    """Beacon Mart's list (Beacon_Mart_Maintenance.xlsx, sheet ProductKIT).

    One row per part: SmartSKU (Beacon's code), ItemDesc (Beacon's name, as printed on
    returns), RCSKU (our item code), Qty+FocMulti (our units per Beacon unit, free items
    included). Rows sharing a SmartSKU form one entry: a carton (one part ×6) or a bundle
    (several parts). Parts with a multiplier of 0 are skipped.
    """
    ws = load_workbook(path, read_only=True, data_only=True)[sheet]
    rows = ws.iter_rows(values_only=True)
    header = {str(h).strip(): i for i, h in enumerate(next(rows)) if h is not None}
    for needed in ("SmartSKU", "ItemDesc", "RCSKU", "Qty+FocMulti"):
        if needed not in header:
            raise KeyError(f"Column '{needed}' not found in {sheet!r}; found {sorted(header)}")
    sku_i, desc_i, rc_i, qty_i = (header[k] for k in ("SmartSKU", "ItemDesc", "RCSKU", "Qty+FocMulti"))

    groups: dict[str, tuple[str, list[Part]]] = {}
    for row in rows:
        sku, desc, rc = _clean(row[sku_i]), _clean(row[desc_i]), _clean(row[rc_i])
        if not (sku and desc and rc):
            continue
        factor = Decimal(str(row[qty_i] or 0))
        _, parts = groups.setdefault(sku, (desc, []))
        if factor > 0:
            parts.append(Part(item_code=rc, qty_factor=factor))
    return [MappingEntry(normalise_code(sku), desc, tuple(parts)) for sku, (desc, parts) in groups.items() if parts]
