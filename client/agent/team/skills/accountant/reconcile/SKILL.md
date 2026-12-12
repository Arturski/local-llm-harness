---
name: reconcile
description: Reconcile a bank statement with the cash book. Matches the lines, classifies what is left (outstanding cheques, deposits in transit, bank charges and interest not yet booked, errors such as swapped digits) and brings both sides to the same adjusted balance. Use for a bank reconciliation, or to compare any two lists of payments that should agree.
---

# Reconcile two lists

1. Find in the note that comes with the files: the closing balance of the bank statement, the balance of the cash book on the same day, that day, the items the last reconciliation left open, and which side is right when the two disagree. If one of these is not given, say which; do not guess it.
2. Both files need the columns date, ref, description, amount, with money in positive and money out negative on both sides. If they differ, convert them with a short script (csv, decimal). Write the items left open last time to `prior.csv` with the columns ref, amount (a cheque is negative).
3. Run
   `python3 scripts/recon.py bank.csv cashbook.csv --bank-balance 7106.66 --book-balance 5585.47 --to 2026-03-31 --prior prior.csv`
   `--to` leaves out lines dated after the reconciliation day. Each line is matched once: by ref and amount, then against `prior.csv`, then by amount with dates at most `--days 7` apart.
4. Read every section of the output:
   - "by amount, check the pair": two lines with the same amount are not always the same payment. Look at the dates and the descriptions.
   - "cleared now, outstanding at the last reconciliation": no adjustment; the book already has it.
   - "SAME REF, DIFFERENT AMOUNT": an error. A difference that divides by 9 points to two swapped digits (1,283.40 written for 1,238.40). The side that is wrong is corrected: `--trust bank` (the default) corrects the book, `--trust book` the bank.
   - "book only": payments not yet presented are deducted from the bank balance, deposits in transit are added to it. An item of `prior.csv` that has still not cleared stays outstanding.
   - "bank only": charges, interest, direct debits and credits. They change the book balance, and each needs a journal entry.
5. The run must end with `CHECK adjusted balances agree: OK`. If it says FAILED, the difference is the clue: look for a line of exactly that amount, for half of it (a line on the wrong side) and for a difference that divides by 9; then check the two closing balances, the day and the prior list. Never add a line to make the two sides agree.
6. Report the adjusted bank balance and the adjusted book balance (the same figure), each class with its lines and its total, and the entries the book still needs. Give every amount with its date and ref.
