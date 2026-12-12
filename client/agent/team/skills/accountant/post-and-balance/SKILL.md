---
name: post-and-balance
description: Keep or check a double-entry journal in a CSV file with a script that refuses unbalanced entries, and print the trial balance, one account's ledger and the statements with their zero checks. Use for journal entries, a trial balance, account balances as of a date, or to find the entry that does not balance.
---

# Post entries and keep the books in balance

The journal is a CSV file with the columns date, ref, account, debit, credit (memo optional); rows with the same ref are one entry. `accounts.csv` (account, type) is the chart of accounts; type is asset, liability, equity, income or expense. Work on the files the task gives you (`--journal FILE --accounts FILE` after the command); do not retype them.

1. Read the note that comes with the books: the period, the accounts, how a balance is to be reported. Write the period down as two dates.
2. Check what is there before you use it: `python3 scripts/books.py check --from 2026-01-01 --to 2026-03-31`. It lists every entry whose debits and credits differ (with the difference, and a hint when it divides by 9 or when half of it is one of the lines), unknown accounts, and entries dated outside the period. Report such entries by ref. Correct one only when asked, and then with a new entry, never by editing a row.
3. Post each new entry from its source document:
   `python3 scripts/books.py post --date 2026-03-14 --ref INV-17 --memo "sale" Dr:trade-receivables:1190.00 Cr:sales:1000.00 Cr:tax-payable:190.00`
   - The date is the date of the document, the ref its number.
   - Debit: an asset or an expense goes up; a liability, equity or income goes down. Credit: the reverse.
   - Amounts are positive, in cents. A reversal is the same entry with the sides exchanged.
   - `REFUSED` means nothing was written (unbalanced, unknown account, ref used before). Fix the lines; never add a line only to make it balance.
4. Trial balance at the period end: `python3 scripts/books.py tb --as-of 2026-03-31`. It takes the lines dated up to that day, wherever they stand in the file, and prints the balances, the totals posted and `CHECK debits = credits: OK`, or the difference and the entries that cause it.
5. One account: `python3 scripts/books.py ledger bank --as-of 2026-03-31` prints its lines in date order, the running balance, and whether the balance is on the normal side of its type (Dr for asset and expense, Cr for liability, equity and income). A balance on the other side is a reason to look at the lines.
6. Statements: `python3 scripts/books.py statements --from 2026-01-01 --to 2026-03-31` prints the income statement of the period, the balance sheet at its end and `CHECK assets = liabilities + equity: OK`.
7. After every change run step 4 again. Report figures from a run whose checks say OK. If a check fails and you were not asked to correct the books, report the figures as recorded and name the entry and the difference.
