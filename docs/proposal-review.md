# Proposal review: AI Invoice Extraction to Excel for AutoCount

> **Update 18 Dec 2026, after seeing a sample and the template.** The documents are
> **goods returns from our customers** (we are the supplier), and the output is an
> **AutoCount Return Request**, not a purchase invoice. Answers so far:
> 1. Document type: Return Request (one Excel per return). DebtorCode and BranchCode
>    are left blank; AutoCount fills them in.
> 2. "Company" = customer. 4 customers, very different PDF layouts. Mapping lists per
>    customer to come; one customer must be matched by item name.
> 3. No UOM conversion: quantity is copied as is.
> 4. Tax, currency and discounts don't apply (the output has only item code, UOM, qty).
>
> The review below was written before this, so read "supplier" as "customer" where
> it talks about mapping, and ignore the creditor / tax points. `CLAUDE.md` is current.

Review of the original proposal (Word document), 18 Dec 2026. The approach and
Option B are sound; the points below should be settled before or during the build.

## Open questions (answer before building the affected part)

1. **Document type(s) in AutoCount.** "Invoice (Credit Note)": Purchase Invoice,
   Supplier Credit Note, Goods Received Note, or several? Each has its own import
   template and required columns. → blocks `export.py`.
2. **What is a "company"?** Samples are "per company": the 4 suppliers (one per
   format), or several of our own companies in AutoCount? If ours, every mapping
   needs a company column. → affects `sql/schema.sql`.
3. **Which import path?** AutoCount built-in Excel import or a plug-in? Need one
   real template that has imported successfully. → put it in `data/templates/`.
4. Tax (SST) codes, foreign currency, line vs invoice-level discounts: which apply?

## Scope gaps

- **UOM mapping**: supplier sells in cartons, we stock in pieces. Mapping table holds
  item code + UOM + conversion factor, keyed on (supplier, supplier item code).
- **Tax codes and currency** mapping.
- **Fuzzy matching only suggests**; a human confirms, and confirmations update the table.
- **Concrete checks**: qty × unit price = line amount; lines sum to subtotal and total;
  tax adds up; duplicate = supplier + invoice number; item code, UOM and creditor exist in AutoCount.
- AutoCount runs on SQL Server → read its item/creditor lists read-only for checks.
  Never write to its database.

## Technical changes vs the proposal

- Use **structured outputs** (schema-enforced reply) plus pydantic.
- **Sonnet 5.5 only for v1** instead of Haiku → Sonnet escalation: under ~$10/month
  at 300 invoices; escalation logic isn't worth it yet. Test Haiku later if volume grows.
- If Haiku is used: thinking is on by default and billed as output; set effort `low`.
- Token estimate is low for multi-page PDFs (each page ≈ 1,500–3,000 tokens as text + image).
  Still cheap; measure in the prototype.
- Batch API discount doesn't fit (staff wait for results). Drop it from the cost section.
- Streamlit login: use company SSO or a reverse proxy in front; VPN alone gives no per-user audit.
- Audit log: PDF hash, raw extraction, every reviewer edit (who/when), export file.

## Cost section

- API prices correct: Haiku 5.5 $0.10/$0.50, Sonnet 5.5 $2/$10 per million tokens.
- Haiku estimates are generous (~$0.20–0.40 at 300 invoices, ~$2–4 at 3,000).
- The 3,000-invoice **total doesn't match its rows** (rows sum to ~$13–140, table says
  $25–120). State the model mix or fix the range.
- Confirm Team plan seat prices on the vendor page.

## Sections to add to the proposal

- **Acceptance criteria**: e.g. ≥98% line accuracy on the test set, zero duplicates
  imported, < X min per invoice including review.
- **Quantified results**: 300 invoices × current minutes each = hours saved/month.
- **Phases and timeline**: prototype on 1 supplier → all 4 formats → parallel run
  with manual entry → go-live.
- **Risks and fallback**: supplier changes layout; API outage (manual entry fallback);
  data-handling note on sending invoices to the Anthropic API.

## Inputs needed to start the prototype

- Sample invoices per format (redacted if needed) → `data/samples/` (git-ignored)
- An AutoCount import template that imported successfully → `data/templates/`
- Current item mapping list, even partial
