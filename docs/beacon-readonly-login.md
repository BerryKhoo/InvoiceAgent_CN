# Beacon Mart item list: read-only database login

The tool reads Beacon Mart's description → item code list straight from the database
it already lives in. It only ever runs one SELECT. Give it a login that **can only read
that one table/view**, so nothing can be changed even if the password leaks.

## 1. Create the login (your DB admin runs this)

Replace names in `<...>`. Ideally point it at a view with just the two columns.

**SQL Server**
```sql
CREATE LOGIN beacon_reader WITH PASSWORD = '<strong password>';
USE <DbName>;
CREATE USER beacon_reader FOR LOGIN beacon_reader;
GRANT SELECT ON <schema>.<beacon_items_table_or_view> TO beacon_reader;
```

**MySQL / MariaDB**
```sql
CREATE USER 'beacon_reader'@'<tool server IP>' IDENTIFIED BY '<strong password>';
GRANT SELECT ON <DbName>.<beacon_items_table_or_view> TO 'beacon_reader'@'<tool server IP>';
```

## 2. Put the details in `.env` on the machine that runs the tool

```
BEACON_DB_URL=mssql+pyodbc://beacon_reader:<password>@<ip>/<DbName>?driver=ODBC+Driver+18+for+SQL+Server
BEACON_ITEMS_SQL=SELECT <beacon description column>, <our sku code column> FROM <table or view>
```

- `.env` is git-ignored: it never goes to GitHub. Never paste the password into chat or code.
- The database should only be reachable from inside the company network (or VPN), not the internet.
- MySQL needs the extra driver: `pip install pymysql`, URL `mysql+pymysql://...`.

## 3. Check

Start the app; Beacon Mart returns should now match by name. If the query returns
nothing, check the column order: description first, then our item code.
