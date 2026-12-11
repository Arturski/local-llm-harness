#!/usr/bin/env python3
"""dbx - look at a SQLite database, run SQL, read query plans, compare results. Standard library only.

  dbx.py schema DB [TABLE...]            per table: columns, types, keys, indexes, row count, NULL and distinct counts, 3 sample rows
  dbx.py run DB "SQL" | --file F         read-only; prints at most 30 rows and the row count
  dbx.py run DB --file F --write         every statement of the file in one transaction; DB.bak is made first if it is not there
  dbx.py plan DB "SQL" | --file F        EXPLAIN QUERY PLAN, with full scans, sort steps and automatic indexes marked
  dbx.py compare OLD NEW "SQL" ["SQL2"]  the query on two files (SQL2 for NEW if its tables differ); exit status 1 if the rows differ
Text values are shown in quotes, so '12' (text) and 12 (number) look different and stray spaces are visible.
Extra SQL function in every command: norm(x) = x trimmed, runs of spaces made one, lower case.
"""
import os, re, sqlite3, sys, urllib.parse
from collections import Counter

ROWS, WIDTH = 30, 40


def norm(x):
    return " ".join(x.split()).lower() if isinstance(x, str) else x


def connect(path, write=False):
    if not os.path.isfile(path): sys.exit("dbx: no such file: %s" % path)
    con = sqlite3.connect(path, isolation_level=None) if write else \
        sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(os.path.abspath(path)), uri=True)
    con.create_function("norm", 1, norm, deterministic=True)
    return con


def show(v):
    if v is None: return "NULL"
    s = repr(v) if isinstance(v, (str, bytes)) else str(v)
    return s if len(s) <= WIDTH else s[:WIDTH - 3] + "..."


def table(names, rows):
    cells = [[str(n) for n in names]] + [[show(v) for v in r] for r in rows]
    wide = [max(len(r[i]) for r in cells) for i in range(len(names))]
    for r in cells: print("   " + "  ".join(c.ljust(w) for c, w in zip(r, wide)).rstrip())


def q(name):
    return '"%s"' % str(name).replace('"', '""')


def statements(sql):
    """The statements of a script, without empty ones."""
    out, cur = [], ""
    for part in sql.split(";"):
        cur += part + ";"
        if sqlite3.complete_statement(cur):
            if re.sub(r"/\*.*?\*/|--[^\n]*", "", cur, flags=re.S).strip(" \n\t\r;"): out.append(cur.strip())
            cur = ""
    if re.sub(r"/\*.*?\*/|--[^\n]*", "", cur, flags=re.S).strip(" \n\t\r;"): out.append(cur.strip().rstrip(";"))
    return out


def tables(con):
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def schema(db, only):
    con = connect(db); names = [t for t in tables(con) if not only or t in only]
    for t in names[:25]:
        n = con.execute("SELECT COUNT(*) FROM %s" % q(t)).fetchone()[0]
        fks = {r[3]: "-> %s.%s" % (r[2], r[4] or "(its key)") for r in con.execute("PRAGMA foreign_key_list(%s)" % q(t))}
        print("== %s: %d rows" % (t, n))
        for _, name, typ, notnull, _, pk in con.execute("PRAGMA table_info(%s)" % q(t)).fetchall()[:40]:
            c = q(name)
            nulls, distinct, folded = con.execute("SELECT COALESCE(SUM(%s IS NULL), 0), COUNT(DISTINCT %s), COUNT(DISTINCT norm(%s)) FROM %s" % (c, c, c, q(t))).fetchone()
            kinds = [r[0] for r in con.execute("SELECT DISTINCT typeof(%s) FROM %s WHERE %s IS NOT NULL" % (c, q(t), c))]
            notes = [x for x in ("PRIMARY KEY" if pk else "", fks.get(name, ""), "NOT NULL" if notnull and not pk else "") if x]
            if distinct == n > 1 and not pk: notes.append("unique")
            if folded < distinct: notes.append("! %d values differ only by case or spaces" % (distinct - folded))
            if len(kinds) > 1: notes.append("! mixed storage: %s" % ", ".join(sorted(kinds)))
            if kinds == ["text"] and con.execute("SELECT COUNT(%s) = COUNT(CASE WHEN CAST(CAST(%s AS REAL) AS TEXT) IN (%s, %s || '.0') THEN 1 END) FROM %s" % (c, c, c, c, q(t))).fetchone()[0]:
                notes.append("! numbers stored as text ('10' < '9')")
            print("   %-22s %-9s null %-6d distinct %-6d %s" % (name[:22], (typ or "-")[:9], nulls, distinct, "  ".join(notes)))
        for _, iname, unique, origin, _ in con.execute("PRAGMA index_list(%s)" % q(t)).fetchall():
            if origin == "pk" and iname.startswith("sqlite_autoindex"): continue
            cols = ", ".join(r[2] or "<expression>" for r in con.execute("PRAGMA index_info(%s)" % q(iname)))
            print("   index %s%s (%s)" % (iname, " UNIQUE" if unique else "", cols))
        cur = con.execute("SELECT * FROM %s LIMIT 3" % q(t))
        table([d[0] for d in cur.description][:12], [r[:12] for r in cur.fetchall()])
    if len(names) > 25: print("... %d more tables: name them to see them: %s" % (len(names) - 25, ", ".join(names[25:])))
    if not names: print("no such table" if only else "no tables")


def run(db, sql, write):
    if write:
        if not os.path.exists(db + ".bak"):
            src = connect(db); dst = sqlite3.connect(db + ".bak"); src.backup(dst); dst.close(); src.close()
            print("backup written: %s.bak" % db)
        con = connect(db, True); before = {t: con.execute("SELECT COUNT(*) FROM %s" % q(t)).fetchone()[0] for t in tables(con)}
        con.execute("BEGIN")
        try:
            for s in statements(sql):
                if re.match(r"(?i)\s*(BEGIN|COMMIT|END)\b", s): continue
                con.execute(s)
            con.execute("COMMIT")
        except sqlite3.Error as e:
            con.execute("ROLLBACK"); print("dbx: SQL error, nothing was changed: %s" % e); return 1
        for t in sorted(set(before) | set(tables(con))):
            now = con.execute("SELECT COUNT(*) FROM %s" % q(t)).fetchone()[0] if t in tables(con) else None
            print("   %-24s %s rows -> %s" % (t, before.get(t, "new:"), "dropped" if now is None else now))
        return 0
    con = connect(db)
    for s in statements(sql):
        try: cur = con.execute(s)
        except sqlite3.Error as e:
            print("dbx: SQL error: %s%s" % (e, " (run is read-only; to change data use --write on a copy)" if "readonly" in str(e) else "")); return 1
        if not cur.description: print("(no result)"); continue
        first = cur.fetchmany(ROWS); more = sum(1 for _ in cur)
        table([d[0] for d in cur.description], first)
        print("%d rows%s" % (len(first) + more, " (first %d shown)" % ROWS if more else ""))
    return 0


def plan(db, sql):
    con = connect(db); known = tables(con); scans = sorts = 0
    for s in statements(sql):
        depth = {0: 0}
        try: rows = con.execute("EXPLAIN QUERY PLAN " + s).fetchall()
        except sqlite3.Error as e: print("dbx: SQL error: %s" % e); return 1
        for ident, parent, _, detail in rows:
            depth[ident] = depth.get(parent, 0) + 1; mark = ""
            m = re.match(r"SCAN (?:TABLE )?(\S+)", detail)
            if "AUTOMATIC" in detail: mark = "<< AUTOMATIC INDEX: built again on every run, create a real one"; scans += 1
            elif m and m.group(1) not in ("CONSTANT", "SUBQUERY") and not re.match(r"SCAN \d+ CONSTANT", detail):
                size = [" of %d rows" % con.execute("SELECT COUNT(*) FROM %s" % q(t)).fetchone()[0] for t in known if re.search(r"\b%s\b" % re.escape(t), detail)]
                mark = "<< FULL SCAN%s" % (size[0] if size else ""); scans += 1
            elif "TEMP B-TREE" in detail: mark = "<< SORT STEP"; sorts += 1
            print(("%s%s   %s" % ("  " * depth[ident], detail, mark)).rstrip())
    print("full scans: %d, sort steps: %d" % (scans, sorts))
    return 0


def compare(old, new, sql_old, sql_new):
    try: a = Counter(connect(old).execute(sql_old).fetchall()); b = Counter(connect(new).execute(sql_new).fetchall())
    except sqlite3.Error as e: print("dbx: SQL error: %s" % e); return 2
    only_old, only_new = a - b, b - a
    print("OLD %s: %d rows   NEW %s: %d rows" % (old, sum(a.values()), new, sum(b.values())))
    if not only_old and not only_new: print("SAME: the rows are equal (order ignored)"); return 0
    print("DIFFERENT: %d rows only in OLD, %d rows only in NEW" % (sum(only_old.values()), sum(only_new.values())))
    for label, side in (("only in OLD", only_old), ("only in NEW", only_new)):
        for row in sorted(side, key=repr)[:5]: print("   %s: %s" % (label, "  ".join(show(v) for v in row)))
    return 1


def main(a):
    write = "--write" in a; a = [x for x in a if x != "--write"]; args = []
    while a:
        if a[0] == "--file" and len(a) > 1:
            try: args.append(open(a[1]).read())
            except OSError as e: sys.exit("dbx: %s" % e)
            a = a[2:]
        else: args.append(a[0]); a = a[1:]
    if len(args) >= 2 and args[0] == "schema": schema(args[1], args[2:]); return 0
    if len(args) == 3 and args[0] == "run": return run(args[1], args[2], write)
    if len(args) == 3 and args[0] == "plan": return plan(args[1], args[2])
    if len(args) in (4, 5) and args[0] == "compare": return compare(args[1], args[2], args[3], args[-1])
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
