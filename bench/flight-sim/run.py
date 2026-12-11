#!/usr/bin/env python3
"""Flight-sim build test: one prompt, one shot, each local model, through Pi.

Each run gets an empty folder inside the Pi sandbox (Docker), three.js on disk
at ~/lib/js/three, and one user message. Nothing else. The script records what
the agent did and how long it took, then judge.py opens what it built in a headless
browser and records whether it loads, draws and reacts to keys.

With --page-check the agent also gets the check_page tool (client/agent/extensions),
so it can look at its own page: script errors, missing files, a screenshot.

  ./run.py --out ~/flightsim-runs --three ~/flightsim-runs/three
  ./run.py --out ~/flightsim-runs --three ... --models qwen3.6:35b --runs 3
  ./run.py --out ~/flightsim-runs-check --three ... --page-check
  ./run.py --out ~/flightsim-runs --summary

Needs: the pi-sandbox image (client/install.sh builds it) and the tunnel to the
proxy on 127.0.0.1:11435.
"""
import argparse, json, os, re, shutil, subprocess, sys, threading, time, urllib.request

PROMPT = "i'm on a plane with no wifi and bored. can you build me a simple flight sim?"

# One line of standing context. In the original demo the model looked in
# ~/lib/js/three before anything else, so it had been told where libraries live.
CONTEXT = "JavaScript libraries kept on this machine for offline use: ~/lib/js/three (three.module.js, three.core.js, addons/).\n"

MODELS = ["inkling-2-mini:nodraft", "qwen3.6:35b", "qwen3.8:27b", "qwen3.5:9b"]
HERE = os.path.dirname(os.path.abspath(__file__))
EXTENSIONS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "client", "agent", "extensions")


def slug(model):
    return re.sub(r"[^a-z0-9.]+", "-", model.lower().replace(":latest", "")).strip("-")


def post(url, body, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def agent_files(d, a):
    os.makedirs(d, exist_ok=True)
    models = [{"id": m, "name": m, "reasoning": True, "input": ["text", "image"] if m in a.sees_images else ["text"],
               "contextWindow": a.context, "maxTokens": a.max_tokens,
               "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}} for m in a.models]
    json.dump({"providers": {"local": {
        "baseUrl": a.base_url, "api": "openai-completions", "apiKey": "local",
        "compat": {"supportsDeveloperRole": False, "supportsStore": False,
                   "supportsReasoningEffort": True, "maxTokensField": "max_tokens"},
        "models": models}}}, open(os.path.join(d, "models.json"), "w"), indent=2)
    json.dump({"defaultProvider": "local", "defaultModel": a.models[0],
               "defaultThinkingLevel": a.thinking, "enableAnalytics": False,
               # Ollama sends nothing while a model writes a tool call; a slow model needs more than Pi's 5 minutes
               "httpIdleTimeoutMs": a.timeout * 1000,
               "compaction": {"enabled": True, "reserveTokens": 8192, "keepRecentTokens": 8000}},
              open(os.path.join(d, "settings.json"), "w"), indent=2)
    open(os.path.join(d, "AGENTS.md"), "w").write(CONTEXT)
    os.makedirs(os.path.join(d, "extensions"), exist_ok=True)
    for name in (["check-page.ts"] if a.page_check else []) + (["playbook.ts"] if a.playbook else []):
        shutil.copy2(os.path.join(EXTENSIONS, name), os.path.join(d, "extensions", name))
    if a.playbook: shutil.copy2(a.playbook, os.path.join(d, "playbook.md"))


def sees_images(model, a):
    """Screenshots only go to models that can read them (Ollama lists "vision" among a model's capabilities)."""
    try: return "vision" in (post(a.host_url + "/api/show", {"model": model}, 30).get("capabilities") or [])
    except Exception: return False


def warm(model, a):
    """Load the model and report how long that took and where it sits."""
    t = time.time()
    post(a.host_url + "/v1/chat/completions",
         {"model": model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1}, 600)
    out = {"load_s": round(time.time() - t, 1)}
    try:
        for m in get(a.host_url + "/api/ps").get("models", []):
            if m.get("name") == model or m.get("model") == model:
                size, vram = m.get("size", 0), m.get("size_vram", 0)
                out.update(mem_gb=round(size / 2**30, 1), gpu_share=round(vram / size, 2) if size else None,
                           context=m.get("context_length"))
    except Exception as e:  # the status call is a nicety
        out["ps_error"] = str(e)
    return out


def run_one(model, n, a):
    base = os.path.join(a.out, slug(model), "run%d" % n)
    res_path = os.path.join(base, "result.json")
    if os.path.exists(res_path) and not a.force:
        print("skip", base, "(done)")
        return
    if os.path.exists(base):
        shutil.rmtree(base)
    work, agent, session = (os.path.join(base, x) for x in ("work", "agent", "session"))
    for d in (work, session):
        os.makedirs(d)
    if a.page_check and a.screenshots and sees_images(model, a): a.sees_images.add(model)
    agent_files(agent, a)

    print("== %s run %d: loading" % (model, n), flush=True)
    info = {"model": model, "run": n, "prompt": PROMPT, "thinking": a.thinking,
            "context_window": a.context, "max_tokens": a.max_tokens,
            "page_check": a.page_check, "screenshots": model in a.sees_images, "playbook": bool(a.playbook)}
    info.update(warm(model, a))

    name = "fsbench-%s-%d" % (slug(model).replace(".", "-"), n)
    cmd = ["docker", "run", "--rm", "--name", name, "-i", "--init",
           "--security-opt", "no-new-privileges", "--pids-limit", "1024",
           "-v", work + ":/root/sim", "-w", "/root/sim",
           "-v", agent + ":/root/.pi/agent", "-v", session + ":/bench/session",
           "-v", os.path.abspath(a.three) + ":/root/lib/js/three:ro",
           a.image, "-p", "--mode", "json", "--provider", "local", "--model", model,
           "--thinking", a.thinking, "--session-dir", "/bench/session", "--no-mcp", "--no-skills", PROMPT]
    t0 = time.time()
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=open(os.path.join(base, "stderr.txt"), "w"), text=True)
    timed_out = []

    def kill():
        timed_out.append(True)
        subprocess.run(["docker", "kill", name], capture_output=True)
    timer = threading.Timer(a.timeout, kill)
    timer.start()

    turns, tools, tool_errors, usage = 0, {}, 0, {"input": 0, "output": 0, "cacheRead": 0}
    model_s, turn_t, last_stop, aborted, final_text = 0.0, None, None, None, ""
    with open(os.path.join(base, "events.jsonl"), "w") as ev:
        for line in p.stdout:
            now = round(time.time() - t0, 2)
            try:
                e = json.loads(line)
            except ValueError:
                continue
            t = e.get("type")
            if t == "message_update":      # streaming deltas: not kept
                continue
            e["_t"] = now
            if t in ("agent_end", "message_start"):
                e.pop("messages", None)
                if t == "message_start":
                    continue
            ev.write(json.dumps(e) + "\n")
            if t == "turn_start":
                turn_t = now
            elif t == "tool_execution_start":
                tools[e["toolName"]] = tools.get(e["toolName"], 0) + 1
                if turn_t is not None:      # model time ends when its tools start
                    model_s += now - turn_t
                    turn_t = None
                print("   %7.1fs  %s %s" % (now, e["toolName"], json.dumps(e.get("args", {}))[:110]), flush=True)
            elif t == "tool_execution_end" and e.get("isError"):
                tool_errors += 1
            elif t == "turn_end":
                turns += 1
                if turn_t is not None:
                    model_s += now - turn_t
                    turn_t = None
                m = e.get("message", {})
                for k in usage:
                    usage[k] += (m.get("usage") or {}).get(k, 0) or 0
                last_stop = m.get("stopReason")
                texts = [c.get("text", "") for c in m.get("content", []) if c.get("type") == "text"]
                if texts:
                    final_text = "\n".join(texts)
            elif t == "agent_settled":
                aborted = e.get("aborted")
    p.wait()
    timer.cancel()
    wall = time.time() - t0

    files, copies = [], []
    for root, dirs, names in os.walk(work):
        # a copied three.js folder is not the model's work: it is not stored, only where it was (judge.py puts it back)
        for d in [d for d in dirs if os.path.exists(os.path.join(root, d, "three.module.js"))]:
            for r2, _, n2 in os.walk(os.path.join(root, d)):
                for f in n2:
                    rel = os.path.relpath(os.path.join(r2, f), os.path.join(root, d))
                    if os.path.exists(os.path.join(a.three, rel)):
                        copies.append({"path": os.path.relpath(os.path.join(r2, f), work), "source": rel})
        dirs[:] = [d for d in dirs if not os.path.exists(os.path.join(root, d, "three.module.js"))]
        for f in names:
            fp = os.path.join(root, f)
            files.append({"path": os.path.relpath(fp, work), "bytes": os.path.getsize(fp)})
    text = ""
    for f in files:
        if f["path"].endswith((".html", ".js", ".mjs", ".css")):
            text += open(os.path.join(work, f["path"]), errors="replace").read()
    urls = sorted(set(u for u in re.findall(r"https?://[^\s\"'`)<>]+", text)
                      if not re.match(r"https?://(localhost|127\.0\.0\.1|www\.w3\.org)", u)))
    info.update(
        wall_s=round(wall, 1), model_s=round(model_s, 1), exit=p.returncode, timed_out=bool(timed_out),
        aborted=aborted, stop_reason=last_stop, turns=turns, tools=tools, tool_errors=tool_errors,
        tokens_in=usage["input"] + usage["cacheRead"], tokens_cached=usage["cacheRead"], tokens_out=usage["output"],
        out_tok_per_s=round(usage["output"] / model_s, 1) if model_s else None,
        lessons=lessons(agent), files=files, three_copies=copies, code_lines=text.count("\n"), uses_three="three" in text.lower(),
        external_urls=urls, final_message=final_text[-1500:])
    json.dump(info, open(res_path, "w"), indent=2)
    print("   done: %.0fs, %d turns, %s tokens out, files: %s" % (
        wall, turns, usage["output"], ", ".join(f["path"] for f in files) or "none"), flush=True)


def lessons(agent):
    """The playbook's counters after the run, and anything the model proposed."""
    out = {}
    for name in ("playbook.md", "playbook-proposals.md"):
        try: out[name] = [l.strip() for l in open(os.path.join(agent, name)) if l.strip()]
        except OSError: pass
    return out or None


def summary(a):
    rows = []
    for m in sorted(os.listdir(a.out)):
        d = os.path.join(a.out, m)
        if not os.path.isdir(d):
            continue
        for r in sorted(os.listdir(d)):
            p = os.path.join(d, r, "result.json")
            if os.path.exists(p):
                rows.append(json.load(open(p)))
    print("| Model | Run | Load | Total | Model time | Turns | Tool calls | Page checks | Tokens out | tok/s | Code lines | Needs network | Verdict |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        auto = r.get("auto") or {}
        fix = (auto.get("with_library_fix") or {}).get("verdict")
        print("| %s | %d | %ss | %ss | %ss | %d | %d | %d | %s | %s | %d | %s | %s |" % (
            r["model"], r["run"], r.get("load_s"), r["wall_s"], r["model_s"], r["turns"],
            sum(r["tools"].values()), r["tools"].get("check_page", 0), r["tokens_out"], r["out_tok_per_s"], r["code_lines"],
            "yes" if r["external_urls"] else "no",
            auto.get("verdict", "not judged") + (" (%s with library paths fixed)" % fix if fix else "")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="folder for run results")
    ap.add_argument("--three", help="folder holding three.module.js, three.core.js and addons/")
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per run")
    ap.add_argument("--thinking", default="medium")
    ap.add_argument("--context", type=int, default=32768)
    ap.add_argument("--max-tokens", type=int, default=16384, help="cap on one reply; 8192 cuts off a one-file game")
    ap.add_argument("--base-url", default="http://host.docker.internal:11435/v1", help="as seen from the sandbox")
    ap.add_argument("--host-url", default="http://127.0.0.1:11435", help="as seen from this machine")
    ap.add_argument("--force", action="store_true", help="redo runs that already have a result")
    ap.add_argument("--image", default="pi-sandbox", help="sandbox image")
    ap.add_argument("--page-check", action="store_true", help="give the agent the check_page tool")
    ap.add_argument("--no-screenshots", dest="screenshots", action="store_false", help="with --page-check: text report only")
    ap.add_argument("--playbook", help="a playbook.md to give the agent (see docs/extensions.md)")
    ap.add_argument("--no-judge", dest="judge", action="store_false", help="skip the automatic verdicts")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    a.out = os.path.abspath(os.path.expanduser(a.out))
    a.models = [m for m in a.models.split(",") if m]
    a.sees_images = set()
    if a.summary:
        return summary(a)
    if not a.three or not os.path.exists(os.path.join(a.three, "three.module.js")):
        sys.exit("--three must point at a folder with three.module.js (npm pack three; copy build/ and examples/jsm as addons/)")
    for m in a.models:
        for n in range(1, a.runs + 1):
            try:
                run_one(m, n, a)
            except Exception as e:
                print("   FAILED %s run %d: %s" % (m, n, e), flush=True)
    if a.judge:
        subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), "--out", a.out, "--three", a.three, "--image", a.image],
                       stdout=subprocess.DEVNULL)
    summary(a)


if __name__ == "__main__":
    main()
