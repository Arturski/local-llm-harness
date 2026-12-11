#!/usr/bin/env python3
"""Serve every flight-sim result, each on its own local port, so each game
sees its folder as the site root (as it did when the model built it).

  ./serve.py --out results --three ~/three      # then open http://127.0.0.1:61740/

--three is needed when a result has no copy of three.js of its own (the copies
are left out of this repo): a request for a library file that is missing from
the result is answered from there.
"""
import argparse, functools, html, http.server, os, threading


class Handler(http.server.SimpleHTTPRequestHandler):
    three = None

    def translate_path(self, path):
        if path.split("?")[0] == "/__stepper.js":       # the test helper, see stepper.js
            return os.path.join(os.path.dirname(os.path.abspath(__file__)), "stepper.js")
        p = super().translate_path(path)
        if not os.path.exists(p) and self.three:
            parts = path.split("?")[0].split("#")[0].split("/")
            for i, part in enumerate(parts):
                if part.lower() in ("three", "three.js", "threejs"):
                    q = os.path.join(self.three, *parts[i + 1:])
                    if os.path.isfile(q):
                        return q
            q = os.path.join(self.three, *[x for x in parts if x not in ("", ".", "..")])
            if os.path.isfile(q):       # a game whose own server mapped / onto the library folder
                return q
            q = os.path.join(self.three, parts[-1])
            if parts[-1] in ("three.module.js", "three.core.js") and os.path.isfile(q):
                return q                # a copy the model made under another name (vendor/, lib/)
        return p

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


def find(out):
    for model in sorted(os.listdir(out)):
        for run in sorted(os.listdir(os.path.join(out, model))) if os.path.isdir(os.path.join(out, model)) else []:
            d = os.path.join(out, model, run)
            work = os.path.join(d, "work") if os.path.isdir(os.path.join(d, "work")) else d
            if os.path.isdir(work) and os.listdir(work):
                yield model, run, work


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--three")
    ap.add_argument("--port", type=int, default=61740, help="index page; games follow on the next ports")
    a = ap.parse_args()
    Handler.three = os.path.abspath(os.path.expanduser(a.three)) if a.three else None
    out = os.path.abspath(os.path.expanduser(a.out))

    rows = []
    for i, (model, run, work) in enumerate(find(out)):
        port = a.port + 1 + i
        start = next((f for f in ("index.html",) if os.path.exists(os.path.join(work, f))), "")
        if not start:
            pages = sorted(os.path.relpath(os.path.join(r, f), work) for r, _, fs in os.walk(work)
                           for f in fs if f.endswith(".html") and "three" not in r.lower())
            start = pages[0] if pages else ""
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=work))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        rows.append((model, run, "http://127.0.0.1:%d/%s" % (port, start)))
        print("%-28s %-5s %s" % (model, run, rows[-1][2]), flush=True)

    page = "<!doctype html><meta charset=utf-8><title>Flight-sim results</title><body style='font:16px system-ui;margin:2rem'>" \
           "<h1>Flight-sim results</h1><ul>" + "".join(
               "<li><a href='%s'>%s, %s</a></li>" % (html.escape(u), html.escape(m), html.escape(r)) for m, r, u in rows) + "</ul>"

    class Index(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = page.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            pass

    print("index: http://127.0.0.1:%d/" % a.port, flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Index).serve_forever()


if __name__ == "__main__":
    main()
