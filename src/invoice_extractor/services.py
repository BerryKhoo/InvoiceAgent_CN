"""Build the mapping and services from settings (used by app.py)."""
from .branches import BranchDirectory
from .config import settings
from .customers import CUSTOMERS
from .mapping_excel import ExcelMappingRepository, load_kit_sheet
from .name_lists import load_name_list


def build_mapping() -> ExcelMappingRepository:
    if not settings.mapping_xlsx:
        raise RuntimeError("MAPPING_XLSX is not set")
    repo = ExcelMappingRepository(settings.mapping_xlsx, CUSTOMERS)
    beacon = next(c for c in CUSTOMERS if c.key == "BEACON")
    if settings.beacon_xlsx:
        repo.add_entries(beacon, load_kit_sheet(settings.beacon_xlsx))
    if settings.beacon_db_url and settings.beacon_items_sql:
        repo.add_names(beacon, load_name_list(settings.beacon_db_url, settings.beacon_items_sql))
    # TODO: also add confirmed matches from db.ConfirmedMatches for every name-matched customer.
    return repo


def build_branches() -> BranchDirectory:
    """Branch codes: "CUSTOMER Mapping" sheet of MAPPING_XLSX, plus Beacon's "Branch" sheet."""
    if not settings.mapping_xlsx:
        raise RuntimeError("MAPPING_XLSX is not set")
    directory = BranchDirectory.from_excel(settings.mapping_xlsx)
    if settings.beacon_xlsx:
        directory.add(BranchDirectory.load_sheet(settings.beacon_xlsx, "Branch", "OutletName", "RCBranch",
                                                 group="BEACON", label="Beacon Branch sheet"))
    return directory
