#!/usr/bin/env python3
"""Does Pi survive a model that goes silent for longer than five minutes?

Ollama sends nothing while a model writes a tool call, so a long file from a slow model looks like a dead
connection. This starts a stand-in model server that answers the first bytes, stays silent for --silence
seconds, then finishes, and runs Pi against it twice: with its default idle timeout and with the setting
from client/agent/settings.json.

  ./test.py [--pi ~/.local/share/pi-host/bin/pi] [--silence 330]
"""
import argparse, http.server, json, os, shutil, subprocess, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))


def server(port, silence):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def chunk(self, obj):
            d = ("data: " + (obj if isinstance(obj, str) else json.dumps(obj)) + "\n\n").encode()
            self.wfile.write(b"%x\r\n%s\r\n" % (len(d), d)); self.wfile.flush()
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(200); self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
            base = {"id": "x", "object": "chat.completion.chunk", "model": "stand-in"}
            try:
                self.chunk({**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}}]})
                time.sleep(silence)
                self.chunk({**base, "choices": [{"index": 0, "delta": {"content": "survived"}}]})
                self.chunk({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
                self.chunk("[DONE]"); self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
            except OSError: pass
    class S(http.server.ThreadingHTTPServer):
        daemon_threads = True
        def handle_error(self, *a): pass                        # Pi hanging up on us is the point of the test
    s = S(("127.0.0.1", port), H); threading.Thread(target=s.serve_forever, daemon=True).start(); return s


def run(pi, port, settings, label, limit):
    home = tempfile.mkdtemp(prefix="idle-")
    agent = os.path.join(home, ".pi", "agent"); os.makedirs(agent)
    models = json.load(open(os.path.join(REPO, "client", "agent", "models.json")))
    for p in models["providers"].values(): p["baseUrl"] = f"http://127.0.0.1:{port}/v1"
    json.dump(models, open(os.path.join(agent, "models.json"), "w"))
    settings = {**settings, "retry": {"enabled": False}}        # one attempt: a retry would hide the timeout
    json.dump(settings, open(os.path.join(agent, "settings.json"), "w"))
    t0 = time.time()
    try:
        r = subprocess.run([pi, "-p", "--no-mcp", "--no-skills", "--no-extensions", "--session-dir", os.path.join(home, "s"), "hello"],
                           env={**os.environ, "HOME": home, "PI_OFFLINE": "1"}, stdin=subprocess.DEVNULL, cwd=home, capture_output=True, text=True, timeout=limit)
        out, code = (r.stdout + r.stderr).strip(), r.returncode
    except subprocess.TimeoutExpired:
        out, code = "no result within the test's own limit", -1
    shutil.rmtree(home, ignore_errors=True)
    ok = "survived" in out
    return {"case": label, "idle_timeout_ms": settings.get("httpIdleTimeoutMs", "default (300000)"), "ok": ok,
            "seconds": round(time.time() - t0), "exit": code, "last_line": out.splitlines()[-1][:160] if out else ""}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi", default=os.path.expanduser("~/.local/share/pi-host/bin/pi"))
    ap.add_argument("--silence", type=int, default=330)
    ap.add_argument("--port", type=int, default=61790)
    a = ap.parse_args()
    server(a.port, a.silence)
    base = json.load(open(os.path.join(REPO, "client", "agent", "settings.json")))
    default = {k: v for k, v in base.items() if k != "httpIdleTimeoutMs"}
    results = [None, None]
    def go(i, s, label): results[i] = run(a.pi, a.port, s, label, a.silence + 120)
    ts = [threading.Thread(target=go, args=(0, default, "Pi's default")), threading.Thread(target=go, args=(1, base, "this repo's setting"))]
    for t in ts: t.start()
    for t in ts: t.join()
    for r in results: print(json.dumps(r))
