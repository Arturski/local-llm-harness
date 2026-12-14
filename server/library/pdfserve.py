#!/usr/bin/env python3
"""Serve the PDF index that pdfindex.py builds: search the library's PDF books and read them page by page.

    python3 server/library/pdfserve.py --db pdf-index.sqlite [--bind 127.0.0.1] [--port 8091]

    GET /search?q=WORDS&n=5   JSON list: title, book, page, url, snippet. Pages with every word (in the text or the
                              document's title and description; porter stemming) first, best match first (BM25);
                              then, if that gives fewer than n, the pages with most of the words.
    GET /page/DOC/PAGE        an HTML page with that PDF page and the next one, titled "<document>, page N"
    GET /health               ok

Read-only: the database is opened read-only and nothing is written. Bind to localhost; reach it over the tunnel.
"""
import argparse, html, json, re, sqlite3, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_local = threading.local()
DB = None


def db():
    if not hasattr(_local, "c"): _local.c = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(DB), uri=True, check_same_thread=False)
    return _local.c


STOP = set("the a an of and or to in on for is are was were be by with at as it its this that from which who what when where how does do did "
           "has have had not".split())


def fts_query(q, op):
    words = [w for w in re.findall(r"\w+", q.lower()) if w not in STOP and (len(w) > 1 or w.isdigit())][:12]
    return (" %s " % op).join('"%s"' % w for w in words)


def search(q, n):
    hits, seen = [], set()
    for op in ("AND", "OR"):                      # every word on the page first; then the pages that have most of them
        m = fts_query(q, op)
        if not m or len(hits) >= n: break
        for h in db().execute("SELECT doc, page, snippet(pages, 0, '', '', ' ... ', 40) FROM pages WHERE pages MATCH ? ORDER BY rank LIMIT ?", (m, 3 * n)):
            key = re.sub(r"\W+", "", h[2].lower())  # the same PDF can sit in two books: show its page once
            if (h[0], h[1]) not in seen and key not in seen and len(hits) < n: seen.update([(h[0], h[1]), key]); hits.append(h)
    out = []
    for doc, pg, s in hits:
        t, bt, au = db().execute("SELECT title, book_title, author FROM docs WHERE id = ?", (doc,)).fetchone()
        out.append({"title": "%s, page %d" % (t, pg), "book": bt, "author": au, "page": pg, "url": "/page/%d/%d" % (doc, pg),
                    "snippet": re.sub(r"\s+", " ", s)[:300]})
    return out


def page(doc, pg):
    d = db().execute("SELECT title, author, book_title, pages, file FROM docs WHERE id = ?", (doc,)).fetchone()
    if not d: return None
    texts = db().execute("SELECT page, text FROM pages WHERE doc = ? AND page IN (?, ?) ORDER BY page", (doc, pg, pg + 1)).fetchall()
    if not texts: return None
    title = "%s, page %d of %d" % (d[0], pg, d[3])
    body = "".join("<h2>Page %d</h2>%s" % (p, "".join("<p>%s</p>" % html.escape(x) for x in re.split(r"\n\s*\n|\n(?=[A-Z0-9•\-])", t) if x.strip()))
                   for p, t in texts)
    return ("<html><head><title>%s</title></head><body><h1>%s</h1><p>%s. %s. File: %s.</p>%s</body></html>"
            % (html.escape(title), html.escape(title), html.escape(d[1] or "unknown author"), html.escape(d[2]), html.escape(d[4]), body))


class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype):
        b = body.encode("utf-8"); self.send_response(code)
        self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/health": return self.send(200, "ok", "text/plain")
            if u.path == "/search":
                n = max(1, min(50, int((q.get("n") or ["5"])[0])))
                return self.send(200, json.dumps(search((q.get("q") or [""])[0], n)), "application/json")
            m = re.fullmatch(r"/page/(\d+)/(\d+)", u.path)
            if m:
                p = page(int(m.group(1)), int(m.group(2)))
                return self.send(200, p, "text/html; charset=utf-8") if p else self.send(404, "no such page", "text/plain")
            self.send(404, "not found", "text/plain")
        except (ValueError, sqlite3.Error) as e: self.send(400, "bad request: %s" % e, "text/plain")

    def log_message(self, *a): pass


def main():
    global DB
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True); ap.add_argument("--bind", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8091)
    a = ap.parse_args(); DB = a.db
    db().execute("SELECT count(*) FROM docs").fetchone()
    ThreadingHTTPServer((a.bind, a.port), H).serve_forever()


if __name__ == "__main__":
    main()
