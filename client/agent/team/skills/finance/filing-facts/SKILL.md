---
name: filing-facts
description: Find the right figures in company filings and record each with entity, period, unit and source before any calculation. Use for any question answered from annual reports, 10-K/10-Q filings or financial statements.
---

# Get the facts out of the filing

1. List the documents and, for each, read the cover block: company, ticker, fiscal year end, and the unit line ("amounts in thousands of euros except per-share data"). Note them; they differ between companies.
2. Write down what the question needs: each line item, for which company, for which period. A ratio on an average balance needs two year-ends; a growth rate needs the first and last year; "latest" means the most recent fiscal year in the filing.
3. Locate each item with a search (`rg -n -i "cash from operations|operating activities" filings/`), then read the lines around the hit to see the statement it is in and which column is which year. Columns are often newest first.
4. Prefer, in this order: the consolidated statement; a note only when the statements do not show the item. Use a restated figure when the filing restated that year and the question does not say otherwise. Segment tables are not company totals.
5. Record every figure before using it:
   `python3 scripts/facts.py add --company NAME --period FY2025 --item "cash from operations" --value 1234.5 --unit "EUR thousands" --source "file.md: cash flow statement, line 212"`
   The script refuses a figure without period, unit and source, and `facts.py list` shows the table. Convert nothing yet; record the number as printed with its own unit.
6. Units: before combining figures, bring them to one unit in code (thousands to millions is /1000). Per-share figures and share counts are usually not in the statement unit.
7. If an item is not in the documents for the period asked, stop and report it as missing. A figure from another year, a segment, or a total you would have to guess a share of is not a substitute.

With live internet, `python3 scripts/sec.py facts TICKER CONCEPT` reads a US company's reported values from SEC's public data service and `sec.py filings TICKER` lists its filings; record what you use the same way.
