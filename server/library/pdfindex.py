#!/usr/bin/env python3
"""Make the PDF books of the offline library searchable.

Some Kiwix books (the zimgit collections: medicine, water, food, post-disaster) are lists of PDFs with no
full-text index, so a search never finds them and the research tool cannot read them. This pulls every PDF from
kiwix-serve, extracts its text page by page (pypdf) and writes it, with each document's title, author and
description, to a SQLite full-text index (FTS5, porter stemming)
that pdfserve.py serves next to Kiwix.

    python3 server/library/pdfindex.py --kiwix http://127.0.0.1:8090 --out pdf-index.sqlite [--books a,b]

Books are found by their listing (database.js); a book with no listing is skipped. Re-running skips PDFs already
indexed, so a new book only costs its own PDFs.
"""
import argparse, ast, io, json, re, sqlite3, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

try:
    import pypdf
except ImportError:
    sys.exit("needs pypdf (pip install pypdf)")


def get(url, timeout=120):
    with urllib.request.urlopen(url, timeout=timeout) as r: return r.read()


def books(kiwix):
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(get(kiwix + "/catalog/v2/entries?count=500"))
    for e in root.findall("a:entry", ns):
        name = e.find("a:name", ns).text
        link = [l.get("href") for l in e.findall("a:link", ns) if l.get("type") == "text/html"]
        if link: yield name, e.find("a:title", ns).text, link[0]          # /content/<book dir>


def listing(kiwix, content):
    try: js = get(kiwix + content + "/database.js").decode("utf-8", "replace")
    except Exception: return None
    m = re.search(r"=\s*(\[.*\])", js, re.S)
    if not m: return None
    try: return ast.literal_eval(m.group(1))
    except (ValueError, SyntaxError): return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kiwix", default="http://127.0.0.1:8090"); ap.add_argument("--out", default="pdf-index.sqlite")
    ap.add_argument("--books", default="")
    a = ap.parse_args()
    db = sqlite3.connect(a.out)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, book TEXT, book_title TEXT, content TEXT, file TEXT,
            title TEXT, author TEXT, about TEXT, pages INTEGER, UNIQUE(content, file));
        CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(text, meta, doc UNINDEXED, page UNINDEXED, tokenize='porter unicode61');
    """)
    for name, btitle, content in books(a.kiwix):
        if a.books and name not in a.books.split(","): continue
        items = listing(a.kiwix, content)
        if not items: continue
        print("%s: %d documents" % (name, len(items)), flush=True)
        for it in items:
            for f in it.get("fp") or []:
                if db.execute("SELECT 1 FROM docs WHERE content=? AND file=?", (content, f)).fetchone(): continue
                url = a.kiwix + content + "/files/" + urllib.parse.quote(f)
                t0 = time.time()
                try:
                    r = pypdf.PdfReader(io.BytesIO(get(url)))
                    texts = []
                    for p in r.pages:
                        try: texts.append(re.sub(r"[ \t]+", " ", p.extract_text() or ""))
                        except Exception: texts.append("")
                except Exception as e:
                    print("   skipped %s: %s" % (f, e), flush=True); continue
                cur = db.execute("INSERT INTO docs (book, book_title, content, file, title, author, about, pages) VALUES (?,?,?,?,?,?,?,?)",
                                 (name, btitle, content, f, it.get("ti") or f, it.get("aut") or "", it.get("dsc") or "", len(texts)))
                meta = " ".join(x for x in (it.get("ti"), it.get("aut"), it.get("dsc"), btitle) if x)      # so "the FEMA guide on ..." finds its pages
                db.executemany("INSERT INTO pages (text, meta, doc, page) VALUES (?,?,?,?)", [(t, meta, cur.lastrowid, i + 1) for i, t in enumerate(texts) if t.strip()])
                db.commit()
                print("   %-60s %4d pages %6.0f KB text %4.0fs" % ((it.get("ti") or f)[:60], len(texts), sum(map(len, texts)) / 1e3, time.time() - t0), flush=True)
    db.execute("INSERT INTO pages(pages) VALUES('optimize')"); db.commit()
    n = db.execute("SELECT count(*), sum(pages) FROM docs").fetchone()
    print(json.dumps({"documents": n[0], "pages": n[1]}))


if __name__ == "__main__":
    main()
