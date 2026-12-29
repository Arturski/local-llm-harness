#!/usr/bin/env python3
"""Run the agent benchmarks: every task of a suite, once per arm per repeat, each in a fresh folder in the sandbox.

  python3 bench/agents/run.py --out DIR [--suites dev,data] [--split tune|test|all] [--arms base,profile] [--runs 3]
                              [--tasks id,suite:id] [--model NAME] [--no-reasoning]

Arms (what the agent is given):
  base      what you had before: plain Pi with its four tools. For a suite whose tasks cannot be done without the
            profile's tools (research), the base is those tools with no instructions and no skills.
  profile   the profile: its instructions and tools, its skills listed for the model to load
  skill     the profile, and the decision model picks one skill whose text is put in front of the task
Arms are interleaved task by task, so every comparison is between runs made minutes apart on the same task.
Rows go to DIR/results.jsonl as they finish; a row that is already there is not run again, so a stopped run can be
restarted with the same command. Read the numbers with bench/agents/report.py.
"""
import argparse, importlib, json, os, shutil, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import pirun


def stop_containers(work):
    """Stop Pi containers still working in this folder. A team step that runs out of time is killed here, but the
    container it started is not its child and would keep using the model while the next runs are measured."""
    try:
        here = os.path.realpath(work)
        for c in subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True, timeout=30).stdout.split():
            wd = subprocess.run(["docker", "inspect", "-f", "{{.Config.WorkingDir}}", c], capture_output=True, text=True, timeout=30).stdout.strip()
            if wd and (os.path.realpath(wd) + "/").startswith(here + "/"): subprocess.run(["docker", "kill", c], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError): pass


def record_manifest(out, args):
    """Keep results from different commits, images or model snapshots in separate directories."""
    manifest_path = os.path.join(out, "manifest.json")
    endpoint = args.metadata_url
    with urllib.request.urlopen(endpoint.rstrip("/") + "/api/tags", timeout=10) as response:
        models = json.load(response)["models"]
    digest = next((model["digest"] for model in models if model["name"] == args.model), None)
    if not digest:
        sys.exit(f"{args.model} isn't installed at {endpoint}")
    manifest = {
        "revision": subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True).strip(),
        "image_id": subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", args.image], text=True).strip(),
        "model_digest": digest,
        "options": {key: value for key, value in vars(args).items() if key != "out"},
    }
    if os.path.exists(manifest_path):
        with open(manifest_path) as source:
            if json.load(source) != manifest:
                sys.exit("This output folder has different benchmark settings. Use a new --out folder.")
    elif os.path.exists(os.path.join(out, "results.jsonl")):
        sys.exit("Existing rows have no manifest. Use a new --out folder.")
    else:
        with open(manifest_path, "w") as target:
            json.dump(manifest, target, indent=2)
            target.write("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True); ap.add_argument("--suites", default=""); ap.add_argument("--split", default="test")
    ap.add_argument("--arms", default="base,profile"); ap.add_argument("--runs", type=int, default=3); ap.add_argument("--tasks", default="")
    ap.add_argument("--model", default="qwen3.6:35b"); ap.add_argument("--base-url", default="http://host.docker.internal:11435/v1")
    ap.add_argument("--timeout", type=int, default=1500); ap.add_argument("--max-turns", type=int, default=60)
    ap.add_argument("--no-reasoning", action="store_true", help="for a model that has no thinking mode: Pi then sends no reasoning setting")
    ap.add_argument("--image", default="pi-sandbox", help="the sandbox image for every arm and every check (pi-sandbox:tools adds the data stack and scanners)")
    ap.add_argument("--metadata-url", help="Ollama/proxy URL reachable from this host. Records model and image identities and checks them on resume.")
    a = ap.parse_args()
    out = os.path.realpath(a.out)
    if ":" in out: ap.error("--out must avoid colons because Docker uses colons in bind mount specifications")
    os.makedirs(os.path.join(out, "work"), exist_ok=True); os.makedirs(os.path.join(out, "events"), exist_ok=True)
    if a.metadata_url: record_manifest(out, a)
    names = [s for s in a.suites.split(",") if s] or sorted(f[:-3] for f in os.listdir(os.path.join(HERE, "suites")) if f.endswith(".py") and not f.startswith("_"))
    agent = os.path.join(out, "agent")
    pirun.agent_dir(agent, a.model, a.base_url, reasoning=not a.no_reasoning)
    shutil.rmtree(os.path.join(agent, "team"), ignore_errors=True)
    shutil.copytree(os.path.join(REPO, "client", "agent", "team"), os.path.join(agent, "team"))
    shutil.copytree(os.path.join(REPO, "client", "agent", "extensions"), os.path.join(agent, "team", "extensions"))
    env = {**os.environ, "PI_SANDBOX_AGENT_DIR": agent, "PI_SANDBOX_IMAGE": a.image}     # one image for all arms: a profile's own choice is overridden
    os.environ["PI_SANDBOX_IMAGE"] = a.image
    res_path = os.path.join(out, "results.jsonl")
    have = set()
    if os.path.exists(res_path):
        for l in open(res_path):
            r = json.loads(l); have.add((r["suite"], r["task"], r["arm"], r["run"]))
    arms = a.arms.split(","); only = set(t for t in a.tasks.split(",") if t)
    for name in names:
        mod = importlib.import_module("suites." + name)
        needs_tools = hasattr(mod, "CORPUS")
        if needs_tools:                                   # the offline document collection behind the search tool
            json.dump(mod.CORPUS(), open(os.path.join(agent, "team", "corpus.json"), "w"))
            json.dump({"corpus": "/root/.pi/agent/team/corpus.json"}, open(os.path.join(agent, "team", "research.json"), "w"))
        for run in range(1, a.runs + 1):
            for t in mod.TASKS:
                if (a.split != "all" and t["split"] != a.split) or (only and t["id"] not in only and "%s:%s" % (name, t["id"]) not in only): continue
                flows = getattr(mod, "RUN", None)        # a suite may bring its own arms: {arm: [team command, ...]} with {prompt} filled in
                use = [x for x in flows if x in arms or a.arms == "base,profile"] if flows else [x for x in arms if x in ("base", "profile", "skill")]
                order = use if (run + mod.TASKS.index(t)) % 2 else use[::-1]       # alternate which arm goes first
                for arm in order:
                    if (name, t["id"], arm, run) in have: continue
                    tag = "%s-%s-%s-r%d" % (name, t["id"], arm, run)
                    work = os.path.join(out, "work", tag); shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
                    t["setup"](work)
                    team = [sys.executable, os.path.join(REPO, "client", "team")]
                    print("== %s  %s" % (time.strftime("%H:%M"), tag), flush=True)
                    t0, m0 = time.time(), time.monotonic()
                    if flows:
                        r = {"final": "", "turns": 0}
                        for step in flows[arm]:
                            try: p = subprocess.run(team + [x.replace("{prompt}", t["prompt"]) for x in step], cwd=work, env=env, capture_output=True, text=True, timeout=a.timeout * 4)
                            except subprocess.TimeoutExpired: r["tripped"] = "timeout"; stop_containers(work); break
                            try:
                                last = json.loads(p.stdout.strip().splitlines()[-1])
                                if "final" in last: r = last
                                else: r["flow"] = last
                            except (ValueError, IndexError): r["error"] = (p.stderr or p.stdout)[-300:] if p.returncode not in (0, 1) else r.get("error")
                        log = os.path.join(work, ".team", "progress.jsonl")
                        if os.path.exists(log):
                            ev = [json.loads(l) for l in open(log)]
                            n = lambda k: sum(1 for e in ev if e["event"] == k)
                            r.update(turns=sum(e.get("turns") or 0 for e in ev if e["event"] == "report"), tokens_out=sum(e.get("tokens_out") or 0 for e in ev if e["event"] == "report"),
                                     wall_s=round(time.time() - t0, 1))
                            r["flow_counts"] = {"worker_runs": n("start"), "false_claims": n("false_claim"), "splits": n("split"), "blocked": n("blocked"), "checks_run": n("check")}
                    else:
                        cmd = team + ["run", "--json", "--timeout", str(a.timeout), "--max-turns", str(a.max_turns), "--events", os.path.join(out, "events", tag + ".jsonl")]
                        if arm == "base": cmd += ["-p", mod.PROFILE, "--bare"] if needs_tools else ["-p", "plain"]
                        elif arm == "profile": cmd += ["-p", mod.PROFILE, "--skill", "listed"]
                        elif arm == "skill": cmd += ["-p", mod.PROFILE, "--skill", "auto"]
                        else: sys.exit("unknown arm " + arm)
                        p = subprocess.run(cmd + [t["prompt"]], cwd=work, env=env, capture_output=True, text=True)
                        try: r = json.loads(p.stdout.strip().splitlines()[-1])
                        except (ValueError, IndexError): r = {"final": "", "turns": 0, "error": (p.stderr or p.stdout)[-400:]}
                    try: c = t["check"](work, r.get("final", ""))
                    except Exception as e: c = {"pass": False, "score": 0.0, "parts": [0, 1], "detail": "check crashed: %r" % e}
                    slept = max(0, round((time.time() - t0) - (time.monotonic() - m0)))     # the monotonic clock stops while this machine sleeps
                    row = {"suite": name, "task": t["id"], "split": t["split"], "arm": arm, "run": run, **c, "slept_s": slept,
                           **{k: r.get(k) for k in ("turns", "wall_s", "tokens_out", "tokens_in", "tripped", "stop", "tools", "tool_errors", "repeat_calls", "compactions", "skills_read", "skill_given", "error", "flow", "flow_counts")},
                           "final": (r.get("final") or "")[-600:]}
                    with open(res_path, "a") as f: f.write(json.dumps(row) + "\n")
                    print("   %s  %d/%d parts  %d steps  %.0fs%s" % ("PASS" if c["pass"] else "fail", c["parts"][0], c["parts"][1], r.get("turns") or 0, time.time() - t0,
                                                                  ("  stopped: %s" % r["tripped"]) if r.get("tripped") else "") + ("  (this machine slept %ds of it)" % slept if slept >= 30 else ""), flush=True)
    print("== done")


if __name__ == "__main__":
    main()
