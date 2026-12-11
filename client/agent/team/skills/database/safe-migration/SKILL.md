---
name: safe-migration
description: Change a schema or move data without losing rows, on a copy, in one transaction, with row counts and contents compared before and after, and safe to run twice. Use for a table split or merge, ALTER, bulk UPDATE or DELETE, or any migration script.
---

# Migrate without losing anything

1. Copy first: `cp DB work.db`. Develop against `work.db` only, and start from a fresh copy after every failed try.
2. Run `python3 scripts/dbx.py schema work.db`. Note the row counts, the NULL counts, and for every column that becomes a key or a lookup value the warning "values differ only by case or spaces". Write down the rule that makes such values one, and what happens to NULL.
3. Write the migration as one script (`migrate.py DBFILE` unless another form was asked for):
   - first look whether the new shape is already there (`PRAGMA table_info(t)`); if so print "already migrated" and exit 0;
   - open with `sqlite3.connect(path, isolation_level=None)` and send `BEGIN` and `COMMIT` yourself, so that CREATE and DROP are inside the transaction; on any error `ROLLBACK` and exit non-zero;
   - create the new tables, fill them with INSERT ... SELECT or a Python loop; to change a table's columns build `t_new`, copy every row, `DROP TABLE t`, `ALTER TABLE t_new RENAME TO t`;
   - use LEFT JOIN when matching rows to the lookup table, so rows whose value is NULL are kept;
   - before COMMIT, assert in the script: the row count equals the count before, and `PRAGMA foreign_key_check` returns no rows.
4. Run it on `work.db`, then compare with the untouched original:
   `python3 scripts/dbx.py compare DB work.db "SELECT id, a, norm(lookup_text) FROM old_table" "SELECT t.id, t.a, norm(l.name) FROM new_table t LEFT JOIN lookup l USING (lookup_id)"`
   It prints both row counts and the rows found on one side only; exit status 0 means equal. `norm(x)` (trimmed, single spaces, lower case) exists only inside dbx.py; compare every other column as it is.
5. Check the keys on `work.db`:
   - `python3 scripts/dbx.py run work.db "PRAGMA foreign_key_check"` prints 0 rows;
   - `python3 scripts/dbx.py run work.db "SELECT norm(name), COUNT(*) FROM lookup GROUP BY 1 HAVING COUNT(*) > 1"` prints 0 rows.
6. Run the script a second time on `work.db`: exit status 0, and the compare of step 4 still says SAME.
7. Run the whole sequence once more on a fresh copy. Touch the real file only if that was asked for, after copying it to `DB.bak`, and say where the backup is.

For a one-off change in SQL, `python3 scripts/dbx.py run work.db --file change.sql --write` runs the file in one transaction, makes `work.db.bak` first and prints each table's row count before and after.
