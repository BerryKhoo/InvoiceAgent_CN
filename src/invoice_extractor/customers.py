"""The customers we receive goods returns from, and how each one is matched.

code_column / name_columns are header names in the mapping workbook
("Product Mapping" sheet). Customer names and layouts here are not sensitive;
the mapping workbook itself is, and stays out of git.
"""
from .mapping import Customer

CUSTOMERS: list[Customer] = [
    Customer(
        key="TRENDCELL", name="Trendcell Sdn Bhd (Jaya Grocer)",
        aliases=["TRENDCELL"], match_by="code",
        code_column="Trendcell Matching",
        branch_groups=["JAYAGROCER", "TRENDCELL"], branch_match_by="name",
        layout_notes="The customer's product code is the PRODUCT CODE column (6 digits, keep leading zeros). "
                     "The document number is 'Document No'. The return date is 'Date Return'. "
                     "The branch is the word(s) right after the company registration number in the top "
                     "header, e.g. 'TRENDCELL SDN BHD(123456-)INTERMARK' -> branch 'INTERMARK', customer "
                     "'TRENDCELL SDN BHD'. Intermark is alot their outlet; it is still the branch.",
    ),
    Customer(
        key="AEON", name="AEON Co. (M) Bhd",
        aliases=["AEON CO"], match_by="code",
        code_column="AEON 2", name_columns=["AEON 1", "AEON WELLNESS"],
        branch_groups=["AEON", "WELLNESS"], branch_match_by="store_code",
        layout_notes="The ITEM CODE column wraps onto two lines (e.g. '0123456' with '7' below it); join them "
                     "into one 8-digit code ('01234567'). Ignore ITEM BARCODE and DOCUMENT NO columns per line. "
                     "Quantity is ACTUAL RETURN QTY (not QTY ISSUED or the check columns). Cost is COST (EXCL. GST) "
                     "UNIT PRICE / AMOUNT. The document number is 'Slip No / GRN No'. The branch is 'Received From', copied as printed (it holds the store number, e.g. 'STORE 1234 XX'). "
                     "Page 2 may repeat the header with no item lines.",
    ),
    Customer(
        key="TFP", name="TFP Retail Sdn Bhd (Village Grocer)",
        aliases=["TFP RETAIL"], match_by="code",
        code_column="ITEM CODE (TFP)", name_columns=["TFP Matching"],
        branch_groups=["VILLAGEGROCER", "TFP"], branch_match_by="name",
        layout_notes="The customer's product code is the 'No.' column (7 digits). The document number is "
                     "'Return Order No.'. Quantity is 'Quantity', unit cost is 'Direct Unit Cost'. The branch is "
                     "the outlet named in 'Ship-from Address' (after '@'). Lines continue on later pages.",
    ),
    Customer(
        key="BEACON", name="Beacon Mart Sdn Bhd",
        aliases=["BEACON MART"], match_by="name",
        # Branches: "Branch" sheet of BEACON_XLSX (OutletName -> RCBranch), see branches.py
        branch_groups=["BEACON"], branch_match_by="name", fixed_debtor_code="RO 003",
        layout_notes="There are no item codes; customer_product_code is null. The branch is after 'BRANCH :'.",
    ),
]


def identify_customer(name_on_pdf: str) -> Customer | None:
    """Match the customer name printed on the PDF to one of CUSTOMERS."""
    from .mapping import normalise_name
    key = normalise_name(name_on_pdf)
    for c in CUSTOMERS:
        if any(normalise_name(a) in key for a in c.aliases):
            return c
    return None
