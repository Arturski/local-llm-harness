"""Shared plumbing for the tests in bench/: run Pi once in its sandbox and record what happened.

  agent_dir(...)   write a throwaway Pi settings folder (models, settings, standing context, extensions)
  run_pi(...)      one `pi -p` call in the sandbox image; returns counts, timings and the final message
  local_proxy(...) a private copy of ctx-proxy on this machine with its own settings, so a test can try a
                   clearing policy without touching the one in everyday use
  ollama_tunnel()  the model API itself (not the everyday proxy) on a local port, for local_proxy to talk to

Nothing here is specific to one test. The flight-sim runner predates it and has its own copy of the same steps.
"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EXTENSIONS = os.path.join(REPO, "client", "agent", "extensions")
PROXY = os.path.join(REPO, "proxy", "ctx-proxy")


def agent_dir(path, model, base_url, context=32768, max_tokens=16384, thinking="medium", timeout=1800,
              agents_md=None, extensions=(), images=False, compaction=None, extra_settings=None, reasoning=True):
    os.makedirs(path, exist_ok=True)
    json.dump({"providers": {"local": {
        "baseUrl": base_url, "api": "openai-completions", "apiKey": "local",
        "compat": {"supportsDeveloperRole": False, "supportsStore": False, "supportsReasoningEffort": True, "maxTokensField": "max_tokens"},
        "models": [{"id": model, "name": model, "reasoning": reasoning, "input": ["text", "image"] if images else ["text"],
                    "contextWindow": context, "maxTokens": max_tokens,
                    "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}]}}},
              open(os.path.join(path, "models.json"), "w"), indent=2)
    settings = {"defaultProvider": "local", "defaultModel": model, "defaultThinkingLevel": thinking, "enableAnalytics": False,
                "httpIdleTimeoutMs": timeout * 1000,
                "compaction": compaction or {"enabled": True, "reserveTokens": 8192, "keepRecentTokens": 8000}}
    settings.update(extra_settings or {})
    json.dump(settings, open(os.path.join(path, "settings.json"), "w"), indent=2)
    if agents_md: open(os.path.join(path, "AGENTS.md"), "w").write(agents_md)
    if extensions:
        os.makedirs(os.path.join(path, "extensions"), exist_ok=True)
        for name in extensions: shutil.copy2(os.path.join(EXTENSIONS, name), os.path.join(path, "extensions", name))
    return path


def run_pi(prompt, work, agent, model, out_dir, image="pi-sandbox", thinking="medium", timeout=1800, mounts=(),
           env=None, name=None, session_dir=None, continue_session=False, quiet=False):
    """Run one prompt. `work` is mounted at /work, `agent` at /root/.pi/agent. Events go to out_dir/events.jsonl."""
    os.makedirs(out_dir, exist_ok=True)
    session_dir = session_dir or os.path.join(out_dir, "session")
    os.makedirs(session_dir, exist_ok=True)
    name = name or "pibench-%d-%d" % (os.getpid(), int(time.time() * 1000) % 10**7)
    cmd = ["docker", "run", "--rm", "--name", name, "-i", "--init", "--security-opt", "no-new-privileges", "--pids-limit", "1024",
           "-v", os.path.abspath(work) + ":/work", "-w", "/work", "-v", os.path.abspath(agent) + ":/root/.pi/agent",
           "-v", os.path.abspath(session_dir) + ":/bench/session"]
    for src, dst in mounts: cmd += ["-v", os.path.abspath(src) + ":" + dst]
    for k, v in (env or {}).items(): cmd += ["-e", "%s=%s" % (k, v)]
    cmd += [image, "-p", "--mode", "json", "--provider", "local", "--model", model, "--thinking", thinking,
            "--session-dir", "/bench/session", "--no-mcp", "--no-skills"]
    if continue_session: cmd.append("--continue")
    cmd.append(prompt)
    t0 = time.time()
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=open(os.path.join(out_dir, "stderr.txt"), "a"), text=True)
    timed_out = []
    def kill():
        timed_out.append(True); subprocess.run(["docker", "kill", name], capture_output=True)
    timer = threading.Timer(timeout, kill); timer.start()
    turns, tools, tool_errors, usage = 0, {}, 0, {"input": 0, "output": 0, "cacheRead": 0}
    model_s, turn_t, stop, final, compactions, calls, retries = 0.0, None, None, "", 0, [], 0
    with open(os.path.join(out_dir, "events.jsonl"), "a") as ev:
        for line in p.stdout:
            now = round(time.time() - t0, 2)
            try: e = json.loads(line)
            except ValueError: continue
            t = e.get("type")
            if t in ("message_update", "message_start"): continue
            e["_t"] = now
            if t == "agent_end": e.pop("messages", None)
            ev.write(json.dumps(e) + "\n")
            if t == "turn_start": turn_t = now
            elif t == "tool_execution_start":
                tools[e["toolName"]] = tools.get(e["toolName"], 0) + 1
                calls.append(e["toolName"] + " " + json.dumps(e.get("args", {}), sort_keys=True))
                if turn_t is not None: model_s += now - turn_t; turn_t = None
                if not quiet: print("   %7.1fs  %s %s" % (now, e["toolName"], json.dumps(e.get("args", {}))[:100]), flush=True)
            elif t == "tool_execution_end" and e.get("isError"): tool_errors += 1
            elif t == "compaction_end" and e.get("result"): compactions += 1
            elif t == "auto_retry_start": retries += 1
            elif t == "turn_end":
                turns += 1
                if turn_t is not None: model_s += now - turn_t; turn_t = None
                m = e.get("message", {})
                for k in usage: usage[k] += (m.get("usage") or {}).get(k, 0) or 0
                stop = m.get("stopReason")
                texts = [c.get("text", "") for c in m.get("content", []) if c.get("type") == "text"]
                if texts: final = "\n".join(texts)
    p.wait(); timer.cancel()
    return {"wall_s": round(time.time() - t0, 1), "model_s": round(model_s, 1), "turns": turns, "tools": tools,
            "tool_errors": tool_errors, "repeat_calls": len(calls) - len(set(calls)), "compactions": compactions, "retries": retries,
            "tokens_read": usage["input"], "tokens_cached": usage["cacheRead"], "tokens_out": usage["output"],
            "stop_reason": stop, "timed_out": bool(timed_out), "exit": p.returncode, "final_message": final[-2000:]}


def port_open(port, host="127.0.0.1"):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def ollama_tunnel(port=11436):
    """The model API on 127.0.0.1:<port>. Opens an SSH forward to the server named in ~/.config/local-llm/server-host
    (written by client/install.sh) unless something already listens there. Returns the process to stop, or None."""
    if port_open(port): return None
    host_file = os.path.expanduser("~/.config/local-llm/server-host")
    if not os.path.exists(host_file): sys.exit("nothing on 127.0.0.1:%d and no %s: forward the server's port 11434 there yourself" % (port, host_file))
    p = subprocess.Popen(["ssh", "-N", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=15",
                          "-L", "127.0.0.1:%d:127.0.0.1:11434" % port, open(host_file).read().strip()])
    for _ in range(40):
        if port_open(port): return p
        time.sleep(0.25)
    p.kill(); sys.exit("could not open the tunnel to the model server")


def local_proxy(config, port, upstream="127.0.0.1:11436"):
    """Start a private ctx-proxy with the given settings ({} for the defaults, {"enabled": False} for none).
    Returns (process, home folder); its log is home/logs/ctx-proxy.log."""
    home = tempfile.mkdtemp(prefix="ctx-proxy-")
    json.dump({"trace": False, **config}, open(os.path.join(home, "config.json"), "w"))
    p = subprocess.Popen([sys.executable, PROXY], env={**os.environ, "CTX_PROXY_HOME": home, "CTX_PROXY_PORT": str(port), "CTX_PROXY_UPSTREAM": upstream},
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if port_open(port): return p, home
        time.sleep(0.25)
    p.kill(); sys.exit("the private proxy did not start on port %d" % port)


def proxy_stats(home):
    """What the private proxy did: requests, how often it cleared or cut tool output, characters kept out."""
    rows = []
    try:
        for line in open(os.path.join(home, "logs", "ctx-proxy.log")):
            try: r = json.loads(line)
            except ValueError: continue
            if "chars_before" in r: rows.append(r)
    except OSError: pass
    steps, prev = 0, 0
    for r in rows:                      # a clearing step is a request where more results are stubs than the one before
        if r["cleared"] > prev: steps += 1
        prev = r["cleared"]
    return {"requests": len(rows), "clearing_steps": steps, "results_cleared": max([r["cleared"] for r in rows] or [0]),
            "results_cut": max([r["capped"] for r in rows] or [0]),
            "chars_kept_out": sum(r["chars_before"] - r["chars_after"] for r in rows)}
