-- Our own tables (APP_DB_URL). Not AutoCount's database.
-- The product mapping itself lives in the Excel workbook staff maintain.

-- Name matches confirmed by staff in the review screen (how name matching "learns").
CREATE TABLE confirmed_match (
    id                    INT IDENTITY PRIMARY KEY,
    customer_key          NVARCHAR(30)  NOT NULL,     -- e.g. BEACON
    customer_description  NVARCHAR(300) NOT NULL,     -- as printed on the PDF
    item_code             NVARCHAR(30)  NOT NULL,     -- our AutoCount item code
    confirmed_by          NVARCHAR(100) NOT NULL,
    confirmed_at          DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_confirmed UNIQUE (customer_key, customer_description)
);

CREATE TABLE processed_return (
    id              INT IDENTITY PRIMARY KEY,
    pdf_sha256      CHAR(64)      NOT NULL,
    file_name       NVARCHAR(260) NOT NULL,
    customer_key    NVARCHAR(30)  NOT NULL,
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
