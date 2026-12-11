---
name: profile-data
description: Describe every data file (columns, types, missing values, duplicates, odd values) before analysing. Use at the start of any task that involves CSV or tabular data.
---

# Profile the data first

1. Run `python3 scripts/profile_data.py FILE...` for every data file (CSV or TSV). It prints, per column: type guess, missing count, distinct count, range or most common values, and warnings about duplicates, mixed formats and suspicious values. It needs no extra libraries.
2. Read the README or data notes and compare them with the profile. Where they disagree, the data wins; note the disagreement.
3. Write `data_notes.md` (under 30 lines):
   - what one row represents, and the key that identifies it;
   - duplicates: exact duplicate rows, and repeated keys with different values, and which you keep;
   - missing values and placeholder codes (-1, 999, 0, "N/A", empty) per column and how you treat them;
   - units and formats that vary within a column (kg and g, two date formats, upper and lower case, stray spaces) and the rule to make them one;
   - which columns are identifiers, dates, groups, outcomes;
   - for a join: how many keys match after cleaning, and how many do not on each side.
4. Clean in code, in one place, following those notes. Print row counts before and after each rule.
5. Only then compute the answer. If a result looks surprising, check it against the profile before reporting it.

Do not drop rows silently and do not fill in missing values unless the notes say how.
