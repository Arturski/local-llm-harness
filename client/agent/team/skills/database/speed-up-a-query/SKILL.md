---
name: speed-up-a-query
description: Make a slow query fast by reading its plan, adding the one index that fits its WHERE, JOIN and ORDER BY, and proving that the plan changed and the rows did not. Use when a query is slow or an index is asked for.
---

# Speed up a query

1. Copy the database: `cp DB work.db`. Keep the query in a file exactly as given; do not rewrite it unless that was asked for.
2. Read the plan: `python3 scripts/dbx.py plan work.db --file q.sql`. `<< FULL SCAN` marks a table read from end to end, `<< SORT STEP` a separate sort, `<< AUTOMATIC INDEX` an index built again on every run.
3. Choose one index per scanned table, with the columns in this order:
   a. the columns compared with `=` in WHERE or in JOIN ... ON;
   b. then the ORDER BY columns, or one column compared with `<`, `>` or BETWEEN.
   The index must hold the expression as the query writes it: `WHERE lower(email) = ?` needs `CREATE INDEX ... ON t (lower(email))`; an index on `email` is not used. In SQLite the same goes for `COLLATE NOCASE` and for `LIKE 'abc%'`, which needs a NOCASE index.
   One index on (a, b) serves a query better than one index per column.
4. Write the statement to `index.sql`, for example `CREATE INDEX parcels_depot_sent ON parcels (depot, sent_at);`, and apply it to the copy: `python3 scripts/dbx.py run work.db --file index.sql --write`.
5. Read the plan again. Required: the table's line says `SEARCH ... USING INDEX` with your index name, there is no `<< FULL SCAN`, and no `<< SORT STEP` if the query has an ORDER BY. `SCAN ... USING INDEX` is still a full scan.
6. If the scan or the sort is still there, the index does not fit. Start again from a fresh copy (`cp DB work.db`), correct `index.sql` and repeat steps 4 and 5. Do not pile more indexes on top.
7. Prove that the result is unchanged: `python3 scripts/dbx.py compare DB work.db --file q.sql` must print SAME (exit status 0).
8. Count what you added: `python3 scripts/dbx.py schema work.db TABLE` lists the indexes. Remove from `index.sql` any index that no plan names, and stay within the number allowed: every index slows down writes.
9. Report the plan before and after and the content of `index.sql`.

On a small sample the timing proves nothing; the plan is the evidence.
