-- Our own tables (APP_DB_URL). Not AutoCount's database.

CREATE TABLE customer (
    customer_key   NVARCHAR(30)  PRIMARY KEY,          -- e.g. TRENDCELL
    name           NVARCHAR(200) NOT NULL,
    match_by       NVARCHAR(10)  NOT NULL DEFAULT 'code' CHECK (match_by IN ('code', 'name')),
    layout_notes   NVARCHAR(MAX) NULL                  -- extraction hints for this customer's PDF layout
);

-- Names as printed on PDFs, normalised (upper case, letters and digits only).
CREATE TABLE customer_alias (
    customer_key   NVARCHAR(30)  NOT NULL REFERENCES customer(customer_key),
    alias_key      NVARCHAR(200) NOT NULL,             -- e.g. TRENDCELLSDNBHD
    PRIMARY KEY (customer_key, alias_key)
);

CREATE TABLE item_mapping (
    id                     INT IDENTITY PRIMARY KEY,
    customer_key           NVARCHAR(30)  NOT NULL REFERENCES customer(customer_key),
    customer_product_code  NVARCHAR(50)  NULL,         -- NULL for name-matched customers
    customer_description   NVARCHAR(300) NULL,
    name_key               NVARCHAR(300) NULL,         -- normalised description, for exact name match
    item_code              NVARCHAR(30)  NOT NULL,     -- our AutoCount item code
    uom                    NVARCHAR(10)  NOT NULL,     -- our AutoCount UOM
    active                 BIT           NOT NULL DEFAULT 1,
    confirmed_by           NVARCHAR(100) NULL,
    confirmed_at           DATETIME2     NULL
);
CREATE INDEX ix_mapping_code ON item_mapping (customer_key, customer_product_code);
CREATE INDEX ix_mapping_name ON item_mapping (customer_key, name_key);

CREATE TABLE processed_return (
    id              INT IDENTITY PRIMARY KEY,
    pdf_sha256      CHAR(64)      NOT NULL,
    file_name       NVARCHAR(260) NOT NULL,
    customer_key    NVARCHAR(30)  NOT NULL REFERENCES customer(customer_key),
    document_no     NVARCHAR(50)  NOT NULL,
    branch_name     NVARCHAR(100) NULL,
    extracted_json  NVARCHAR(MAX) NOT NULL,   -- raw Claude output
    final_json      NVARCHAR(MAX) NOT NULL,   -- after reviewer edits
    processed_by    NVARCHAR(100) NOT NULL,
    processed_at    DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    export_file     NVARCHAR(260) NULL,
    CONSTRAINT uq_return UNIQUE (customer_key, document_no)
);

CREATE TABLE review_edit (
    id                   INT IDENTITY PRIMARY KEY,
    processed_return_id  INT NOT NULL REFERENCES processed_return(id),
    line_no              INT NULL,
    field                NVARCHAR(50)  NOT NULL,
    old_value            NVARCHAR(400) NULL,
    new_value            NVARCHAR(400) NULL,
    edited_by            NVARCHAR(100) NOT NULL,
    edited_at            DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);
