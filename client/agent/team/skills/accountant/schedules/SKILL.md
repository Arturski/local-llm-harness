---
name: schedules
description: Build depreciation schedules (straight line, declining balance, residual value, part-year rule), loan amortisation tables, receivables ageing buckets and tax on net or gross amounts, with a script that uses decimal money and the rounding rule you give it. Use when a figure comes from a rule applied over years, assets, invoices or lines.
---

# Schedules from stated rules

First write down, from the policy or the request, every rule the schedule needs. If one is missing, name it in the answer; do not choose one yourself.

1. Depreciation needs the method, the life or the rate, the residual value, the part-year rule and the year end.
   `python3 scripts/sched.py dep --cost 18400 --residual 2400 --life 5 --method sl --bought 2026-03-17 --first-year month`
   `python3 scripts/sched.py dep --cost 26000 --residual 3000 --method db --rate 25 --bought 2025-05-20 --first-year month --years 4`
   - `--first-year`: `month` (the month of purchase counts in full), `next-month`, `half`, `full` or `days`. March to December is 10 months, not 9.
   - sl: (cost - residual) / life a year. db: the rate times the net book value at the start of the year; the residual value is not deducted first, and the asset stops at its residual value.
   - Run it for every asset from its own purchase date, also when only one year is asked for: that year's charge and net book value depend on the years before, and an asset at the end of its life gets only what is left.
   - Add up the lines of the year asked for in a short script. No net book value may be below the residual value.
2. Loan: `python3 scripts/sched.py loan --principal 24000 --rate 6.5 --payments 36`. Interest is rounded each period, the last payment takes the difference, and the balance must end at 0.00.
3. Ageing: `python3 scripts/sched.py age invoices.csv --as-of 2026-03-31 --credits receipts.csv credit_notes.csv`
   - Open amount = the invoice less the receipts and credit notes dated up to the report date.
   - The bucket comes from the invoice date (or `--basis due`), never from the date of a receipt. Day 30 is in 0-30, day 31 in 31-60.
   - The line "left out because dated after" is the cut-off; the check line must say OK.
4. Tax: `python3 scripts/sched.py tax --rate 19 --net 2.50 2.50`, or `--gross 119.00`.
   - Net amounts: tax = net x rate / 100. Gross amounts: tax = gross x rate / (100 + rate), not gross x rate.
   - The script prints the tax rounded per amount and rounded once on the sum. When they differ, the policy says which applies: per line, per document or per return.
   - For a whole file, group the lines in a script with `decimal.Decimal` and round once per group the policy names, with `quantize(Decimal("0.01"), ROUND_HALF_UP)`. Credit notes are deducted.
5. Check one line of each schedule by hand, and state the rules you used next to the result.
