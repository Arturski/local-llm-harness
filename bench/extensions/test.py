#!/usr/bin/env python3
"""Plumbing test for the Pi extensions in client/agent/extensions, with no model involved.

A stand-in model server plays a fixed script (call this tool, then say this) and records every request Pi
sends it. That shows whether each extension does its part: the tool exists and writes its file, and the notes,
memory list and playbook really arrive in the next request, in the place they should.

  ./test.py [--pi ~/.local/share/pi-host/bin/pi]        exit status 0 if every check passes
"""
import argparse, http.server, json, os, shutil, subprocess, sys, tempfile, threading

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
EXT = os.path.join(REPO, "client", "agent", "extensions")


class Model:
    """Answers each request with the next step of a script; a step is ("call", tool, args) or ("say", text)."""
    def __init__(self, port):
        self.script, self.requests = [], []
        model = self
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                model.requests.append(body)
                step = model.script.pop(0) if model.script else ("say", "done")
                base = {"id": "x", "object": "chat.completion.chunk", "model": "stand-in"}
                delta = ({"role": "assistant", "content": step[1]} if step[0] == "say" else
                         {"role": "assistant", "tool_calls": [{"index": 0, "id": "call_%d" % len(model.requests), "type": "function",
                                                                "function": {"name": step[1], "arguments": json.dumps(step[2])}}]})
                chunks = [{**base, "choices": [{"index": 0, "delta": delta}]},
                          {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop" if step[0] == "say" else "tool_calls"}],
                           "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}]
                self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
                for c in chunks + ["[DONE]"]:
                    d = ("data: " + (c if isinstance(c, str) else json.dumps(c)) + "\n\n").encode()
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(d), d))
                self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True
            def handle_error(self, *a): pass
        self.server = S(("127.0.0.1", port), H); threading.Thread(target=self.server.serve_forever, daemon=True).start()


def text_of(msg):
    c = msg.get("content")
    return c if isinstance(c, str) else " ".join(p.get("text", "") for p in c or [] if isinstance(p, dict))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi", default=os.path.expanduser("~/.local/share/pi-host/bin/pi")); ap.add_argument("--port", type=int, default=61795)
    a = ap.parse_args()
    model = Model(a.port)
    home = tempfile.mkdtemp(prefix="ext-test-"); agent = os.path.join(home, ".pi", "agent"); work = os.path.join(home, "project")
    os.makedirs(os.path.join(agent, "extensions")); os.makedirs(work)
    for f in os.listdir(EXT): shutil.copy2(os.path.join(EXT, f), os.path.join(agent, "extensions", f))
    models = json.load(open(os.path.join(REPO, "client", "agent", "models.json")))
    for p in models["providers"].values(): p["baseUrl"] = "http://127.0.0.1:%d/v1" % a.port
    json.dump(models, open(os.path.join(agent, "models.json"), "w"))
    json.dump({"defaultProvider": "local", "defaultModel": "qwen3.6:35b", "enableAnalytics": False, "retry": {"enabled": False}}, open(os.path.join(agent, "settings.json"), "w"))
    open(os.path.join(agent, "playbook.md"), "w").write("- [L1] (used 2, helped 1) Load three.js as an ES module.\n")

    def pi(prompt, script, cwd=work):
        model.script, model.requests = list(script), []
        r = subprocess.run([a.pi, "-p", "--no-mcp", "--no-skills", "--session-dir", os.path.join(home, "sessions"), prompt],
                           env={**os.environ, "HOME": home, "PI_OFFLINE": "1"}, stdin=subprocess.DEVNULL, cwd=cwd, capture_output=True, text=True, timeout=120)
        return r, list(model.requests)

    results = []
    def check(name, ok, detail=""):
        results.append(ok); print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "   " + str(detail)[:300]))

    # session 1: the model takes a note, remembers a fact, reports on a lesson and proposes one
    r, reqs = pi("first task", [("call", "notes", {"text": "GOAL: build the thing. FORMAT: dates as DD.MM.YYYY"}),
                                ("call", "remember", {"title": "Staging server", "text": "The staging server is called heron."}),
                                ("call", "lesson_feedback", {"id": "L1", "helped": True}),
                                ("call", "propose_lesson", {"lesson": "Check the page in a browser before saying it works.", "evidence": "said done, page was blank"}),
                                ("say", "all done")])
    check("pi ran and finished", r.returncode == 0 and "all done" in r.stdout, r.stderr or r.stdout)
    tools = [t["function"]["name"] for t in (reqs[0].get("tools") or [])] if reqs else []
    for t in ("notes", "remember", "recall", "lesson_feedback", "propose_lesson"): check("tool offered: " + t, t in tools, tools)
    system = text_of(reqs[0]["messages"][0]) if reqs else ""
    check("playbook is in the system prompt", "<playbook>" in system and "[L1] Load three.js" in system, system[-400:])
    check("no notes recited before any exist", reqs and "<notes>" not in text_of(reqs[0]["messages"][-1]))
    last = reqs[1]["messages"][-1] if len(reqs) > 1 else {}
    check("notes recited at the end of the next request", last.get("role") == "user" and "<notes>" in text_of(last) and "DD.MM.YYYY" in text_of(last), last)
    check("the prompt before the notes is unchanged from request to request",
          len(reqs) > 2 and json.dumps(reqs[2]["messages"][:len(reqs[1]["messages"]) - 1]) == json.dumps(reqs[1]["messages"][:-1]))
    notes_dir = os.path.join(agent, "notes")
    check("notes file written", os.path.isdir(notes_dir) and any("GOAL" in open(os.path.join(notes_dir, f)).read() for f in os.listdir(notes_dir)))
    mem = os.path.join(agent, "memory"); files = os.listdir(mem) if os.path.isdir(mem) else []
    check("memory file written, scoped to the project", len(files) == 1 and "heron" in open(os.path.join(mem, files[0])).read()
          and "scope: " + os.path.realpath(work) in open(os.path.join(mem, files[0])).read().replace("scope: " + work, "scope: " + os.path.realpath(work)), files)
    book = open(os.path.join(agent, "playbook.md")).read()
    check("lesson counters moved, text untouched", "- [L1] (used 3, helped 2) Load three.js as an ES module." in book, book)
    props = open(os.path.join(agent, "playbook-proposals.md")).read() if os.path.exists(os.path.join(agent, "playbook-proposals.md")) else ""
    check("proposed lesson is waiting, not in the playbook", "Check the page in a browser" in props and "Check the page" not in book, props)

    # session 2: a new session sees the memory, and no notes from the first one
    r, reqs = pi("second task", [("call", "recall", {"query": "staging server name"}), ("say", "heron")])
    system = text_of(reqs[0]["messages"][0]) if reqs else ""
    check("memory list is in a new session's system prompt", "<memory>" in system and "heron" in system, system[-400:])
    check("a new session starts with empty notes", reqs and all("<notes>" not in text_of(m) for m in reqs[0]["messages"]))
    tool_msgs = [text_of(m) for m in reqs[1]["messages"] if m.get("role") == "tool"] if len(reqs) > 1 else []
    check("recall finds the memory", any("heron" in t for t in tool_msgs), tool_msgs)
    check("recall includes provenance", any("user-reported" in t for t in tool_msgs), tool_msgs)
    other = os.path.join(home, "other")
    os.mkdir(other)
    _, reqs = pi("another project", [("call", "recall", {"query": "staging server"}), ("say", "done")], cwd=other)
    check("project memory is hidden in another directory", len(reqs) == 2 and
          all("heron" not in text_of(m) for request in reqs for m in request["messages"]))
    with open(os.path.join(mem, "porter-fixture.md"), "w") as fixture:
        fixture.write(f"---\nscope: {os.path.realpath(work)}\ntitle: Build steps\n---\nThe runner runs checks.\n")
    _, reqs = pi("find how the build works", [("call", "recall", {"query": "running"}), ("say", "done")])
    tool_msgs = [text_of(m) for m in reqs[1]["messages"] if m.get("role") == "tool"] if len(reqs) > 1 else []
    check("SQLite full-text search matches inflected words", any("runs checks" in t for t in tool_msgs), tool_msgs)

    with open(os.path.join(work, "example.py"), "w") as fixture:
        fixture.write("def compute_total():\n    return 7\n\ncompute_total()\n")
    _, reqs = pi("find the symbol", [("call", "code_lookup", {"symbol": "compute_total"}), ("say", "done")])
    tool_msgs = [text_of(m) for m in reqs[1]["messages"] if m.get("role") == "tool"] if len(reqs) > 1 else []
    check("code lookup returns the definition and reference", any("definition? ./example.py:1" in t and "./example.py:4" in t for t in tool_msgs), tool_msgs)

    # a note over the limit is refused and nothing is lost
    r, reqs = pi("third task", [("call", "notes", {"text": "keep this"}), ("call", "notes", {"text": "x" * 7000}), ("say", "ok")])
    tool_msgs = [text_of(m) for m in reqs[2]["messages"] if m.get("role") == "tool"] if len(reqs) > 2 else []
    check("an oversized note is refused", any("limit" in t for t in tool_msgs), tool_msgs[-1:] )
    check("the earlier note survives the refusal", len(reqs) > 2 and "keep this" in text_of(reqs[2]["messages"][-1]))

    # many substantial tool outputs: old results should be replaced before they crowd out current work
    script = [("call", "bash", {"command": "python3 -c \"print('x' * 3000)\""}) for _ in range(10)] + [("say", "done")]
    r, reqs = pi("long context task", script)
    hidden = any("Old output hidden to save context" in text_of(m) for request in reqs for m in request.get("messages", []))
    check("lean-context masks old tool output in a long session", r.returncode == 0 and hidden, r.stderr or "no masked result reached the model")

    fixture = os.path.join(agent, "extensions", "00-starved-budget.ts")
    with open(fixture, "w") as f:
        f.write('export default (pi: any) => { pi.on("before_provider_request", async (e: any) => ({...e.payload, max_tokens: 1})); };')
    r, reqs = pi("simulated truncated budget", script)
    restored = [request["max_tokens"] for request in reqs if any(
        "Old output hidden to save context" in text_of(m) for m in request.get("messages", []))]
    check("local Pi restores a starved budget after trimming", r.returncode == 0 and reqs and reqs[0].get("max_tokens") == 1
          and any(256 <= limit <= 8192 for limit in restored), restored)

    shutil.rmtree(home, ignore_errors=True)
    print("\n%d of %d checks passed" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
