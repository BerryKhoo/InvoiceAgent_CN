"""Build the mapping and services from settings (used by app.py)."""
from .config import settings
from .customers import CUSTOMERS
from .mapping_excel import ExcelMappingRepository
from .name_lists import load_name_list


def build_mapping() -> ExcelMappingRepository:
    if not settings.mapping_xlsx:
        raise RuntimeError("MAPPING_XLSX is not set")
    repo = ExcelMappingRepository(settings.mapping_xlsx, CUSTOMERS)
    if settings.beacon_db_url and settings.beacon_items_sql:
        beacon = next(c for c in CUSTOMERS if c.key == "BEACON")
        repo.add_names(beacon, load_name_list(settings.beacon_db_url, settings.beacon_items_sql))
    # TODO: also add confirmed matches from db.ConfirmedMatches for every name-matched customer.
    return repo
