---
name: explore-and-query
description: Look at a database's tables and sample rows, then build a SQL query in steps and check it by running it. Use for any question to be answered with SQL, and when an existing query returns wrong numbers.
---

# Explore, then query

1. Run `python3 scripts/dbx.py schema DB`. Per table it prints columns, types, keys, the row count, NULL and distinct counts, warnings (values that differ only by case or spaces, numbers stored as text) and three sample rows. Read the README or notes too; where they disagree with the data, the data wins.
2. Write `query_notes.md`, under 15 lines: what one row of each table you need is (its grain); what one row of the result is; which columns hold NULL; which keys repeat; how dates and times are written.
3. Start from the table that has the result's grain and note its count: `python3 scripts/dbx.py run DB "SELECT COUNT(*) FROM t WHERE ..."`.
4. Add one join or filter at a time and run the count again.
   - The count grew: the joined table has several rows per key. Reduce it to one row per key in a subquery (`SELECT key, SUM(x) AS x FROM child GROUP BY key`) and join that. Two child tables are summed separately, never joined to each other.
   - The count shrank: rows without a match were dropped. If they belong in the result use LEFT JOIN, and `COALESCE(x, 0)` for their sums.
5. Put the finished query in a file and run it: `python3 scripts/dbx.py run DB --file query.sql` (at most 30 rows are shown, with the row count). The row count must equal `SELECT COUNT(DISTINCT key)` over the result's grain.
6. Check one key by hand: list its raw rows with a plain `SELECT * FROM child WHERE key = ...`, add them up with a second, simpler query, and compare with the query's row for that key. Repeat for a key that has no child rows.
7. Test on a tiny case. Write a Python script that creates `tiny.db` with the same tables and 3 to 6 rows each: one key with two rows in every child table, one key with none, one NULL, one tie, one row on each edge of the date range. Write the expected result down first, then run the query on `tiny.db` and compare.
8. For a query that is wrong: run it first and write down what is wrong with the output (too many rows, numbers too large, keys missing, nothing at all). Then test its parts alone: each join by its row count, each condition in WHERE or ON by the rows it removes, each subquery by what it returns (any NULL?). Change one thing, run again, then do steps 5 to 7.

Deliver one statement unless more were asked for, with the columns and the ORDER BY that were asked for.
