-- Our own tables (APP_DB_URL). Not AutoCount's database.
-- TODO: add company_code to both tables if open question 2 says we have several companies.

CREATE TABLE item_mapping (
    id                   INT IDENTITY PRIMARY KEY,
    supplier_code        NVARCHAR(20)  NOT NULL,   -- AutoCount creditor code
    supplier_item_code   NVARCHAR(50)  NOT NULL,
    supplier_description NVARCHAR(200) NULL,
    item_code            NVARCHAR(30)  NOT NULL,   -- AutoCount item code
    uom                  NVARCHAR(10)  NOT NULL,   -- AutoCount UOM
    uom_factor           DECIMAL(18,6) NOT NULL DEFAULT 1,  -- supplier qty × factor = our qty
    active               BIT           NOT NULL DEFAULT 1,
    confirmed_by         NVARCHAR(100) NULL,
    confirmed_at         DATETIME2     NULL,
    CONSTRAINT uq_mapping UNIQUE (supplier_code, supplier_item_code)
);

CREATE TABLE processed_invoice (
    id                   INT IDENTITY PRIMARY KEY,
    pdf_sha256           CHAR(64)      NOT NULL,
    file_name            NVARCHAR(260) NOT NULL,
    supplier_code        NVARCHAR(20)  NOT NULL,
    supplier_invoice_no  NVARCHAR(50)  NOT NULL,
    doc_type             NVARCHAR(20)  NOT NULL,
    extracted_json       NVARCHAR(MAX) NOT NULL,   -- raw Claude output
    final_json           NVARCHAR(MAX) NOT NULL,   -- after reviewer edits
    processed_by         NVARCHAR(100) NOT NULL,
    processed_at         DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    export_file          NVARCHAR(260) NULL,
    CONSTRAINT uq_invoice UNIQUE (supplier_code, supplier_invoice_no, doc_type)
);

CREATE TABLE review_edit (
    id                   INT IDENTITY PRIMARY KEY,
    processed_invoice_id INT NOT NULL REFERENCES processed_invoice(id),
    line_no              INT NULL,
    field                NVARCHAR(50)  NOT NULL,
    old_value            NVARCHAR(400) NULL,
    new_value            NVARCHAR(400) NULL,
    edited_by            NVARCHAR(100) NOT NULL,
    edited_at            DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME()
);
