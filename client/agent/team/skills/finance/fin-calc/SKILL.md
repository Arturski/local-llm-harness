---
name: fin-calc
description: Compute financial ratios and growth rates with a library of named formulas and check units, sign and period. Use whenever a financial number has to be calculated.
---

# Calculate with named formulas

1. Run `python3 scripts/formulas.py list` to see the formulas with their definitions, or `formulas.py show NAME`. Pick the one whose definition matches the question. If the question gives its own definition, that wins: compute it step by step in a short script instead.
2. Bring all inputs to the same unit first (a script line, not in your head) and say which unit.
3. Run it: `python3 scripts/formulas.py calc fcf_margin cfo=412.3 capex=96.1 revenue=2150.0`. It prints the formula, the inputs and the result. Capital expenditure and other outflows are entered as positive amounts even when the filing prints them in brackets.
4. Conventions to check every time:
   - "average" ratios use (opening balance + closing balance) / 2, where the opening balance is the prior year-end;
   - growth over several years: CAGR uses the number of intervals (2023 to 2025 is 2 years), not the number of columns;
   - margins and returns are reported as percentages unless asked otherwise;
   - EBITDA = operating income + depreciation and amortisation (from the cash-flow statement or a note), not net income;
   - net debt = all borrowings (current and non-current, including current portion of long-term debt) minus cash and cash equivalents;
   - per-share values divide by the share count of the same period (diluted when asked for diluted).
5. Sanity check: is the sign right, is the percentage in a believable range for a company, would the prior-year column or the other unit give an answer 10x or 1000x different? If two readings are possible, compute both and say which the question's wording selects.
6. Report the value, its unit, the formula, and for each input its fact id or source.
