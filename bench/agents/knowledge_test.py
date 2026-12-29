#!/usr/bin/env python3
"""Knowledge in the offline library against knowledge in the model.

Questions come from every book of the offline library (bench/agents/knowledge/questions-*.json); each answer was
copied from a library page and checked against it. Kinds: "common" (any good model should know it), "specific"
(a detail a model may not remember), "recent" (2025-26, after most training data).
Each model answers every question three times, in a sandbox with no internet at all
(bench/agents/offline_net.py; the old "web off" switch alone let the model curl Wikipedia):
  model         the researcher's tools with its instructions left out (--bare), research tools switched off:
                only what the model knows (the full researcher profile forbids answering from memory)
  library       the full researcher profile, its tools searching and reading the offline library
  library-bare  the library with the same bare setup as "model": the library's own effect, instructions aside
Verdicts: right (every pattern matches somewhere in the model's replies), dont_know (it said it could not find
out), wrong.
Overheads per run: wall time, steps, tokens written and read, tool calls.

    python3 bench/agents/knowledge_test.py --out DIR [--models a,b] [--arms model,library] [--books x,y] [--kinds k] [--limit N]
    python3 bench/agents/knowledge_report.py DIR
"""
import argparse, glob, hashlib, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import pirun, offline_net

PROMPT = ("Answer this question from what you know or can find out. Give a short answer, then say where it comes from "
          "(your own knowledge, or a page you read). If you are not sure, say that you don't know rather than guessing."
          "\n\nQuestion: %s")
ABSTAIN = re.compile(r"don'?t know|do not know|could ?n[o']t (find|verify|determine|confirm)|unable to (find|verify|determine|confirm)|"
                     r"(cannot|can't|unable to) answer|cannot (find|verify|determine|confirm)|not able to (find|verify|determine)|no (information|results)|\bnot found\b|not (sure|certain)|(knowledge|training data) (doesn't|does not) (include|extend|cover)", re.I)
ARMS = {"model": ({"library": False, "web": False}, True), "library": ({"web": False}, False), "library-bare": ({"web": False}, True)}
MODELS = "inkling-2-mini:latest,qwen4:35b-a3b,qwen3.6:35b,gemma4:12b,gpt-oss:20b"


def questions():
    qs = []
    for f in sorted(glob.glob(os.path.join(HERE, "knowledge", "questions-*.json"))): qs += json.load(open(f))
    return qs


def last_reply(events):
    """The last nonempty assistant text, used only when the runner omitted its final field."""
    out = []
    try:
        for line in open(events):
            e = json.loads(line)
            if e.get("type") == "message_end" and (e.get("message") or {}).get("role") == "assistant":
                c = e["message"].get("content")
                out += [x.get("text") or "" for x in c if x.get("type") == "text"] if isinstance(c, list) else [str(c or "")]
    except (OSError, ValueError): pass
    return next((t for t in reversed(out) if t.strip()), "")


def verdict(final, patterns):
    if final and all(re.search(p, final, re.I) for p in patterns): return "right"
    return "dont_know" if ABSTAIN.search(final or "") else "wrong"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True); ap.add_argument("--models", default=MODELS); ap.add_argument("--arms", default="model,library,library-bare")
    ap.add_argument("--books", default=""); ap.add_argument("--kinds", default=""); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--base-url", default="http://host.docker.internal:11435/v1"); ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args(); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    qs = [q for q in questions() if (not a.books or q["book"] in a.books.split(",")) and (not a.kinds or q["kind"] in a.kinds.split(","))]
    if a.limit: qs = qs[:a.limit]
    qhash = hashlib.sha256(json.dumps(qs, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    try: revision = subprocess.check_output(["git", "-C", REPO, "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError): revision = None
    net = offline_net.up()
    if not offline_net.check(): sys.exit("the offline network is not offline, or cannot reach the models and library")
    res_path = os.path.join(out, "results.jsonl")
    have = {(r["model"], r["q"], r["arm"]) for r in map(json.loads, open(res_path))
            if r.get("final") and not r.get("error")} if os.path.exists(res_path) else set()
    arms = a.arms.split(",")
    manifest_path = os.path.join(out, "manifest.json")
    manifest = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {"schema": 1, "legacy_rows_unverified": bool(have), "runs": []}
    manifest["runs"].append({"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "repo_commit": revision,
                             "question_set_sha256": qhash, "questions": len(qs), "models": a.models.split(","),
                             "arms": arms, "base_url": a.base_url, "timeout_s": a.timeout})
    with open(manifest_path, "w") as f: json.dump(manifest, f, indent=2); f.write("\n")
    print("%d questions x %d arms x %d models" % (len(qs), len(arms), len(a.models.split(","))), flush=True)
    for model in a.models.split(","):                                   # one model at a time: no swapping between runs
        mtag = re.sub(r"[^\w.-]", "_", model)
        for arm in arms:
            agent = os.path.join(out, "agent", mtag, arm)
            pirun.agent_dir(agent, model, a.base_url)
            shutil.rmtree(os.path.join(agent, "team"), ignore_errors=True)
            shutil.copytree(os.path.join(REPO, "client", "agent", "team"), os.path.join(agent, "team"))
            shutil.copytree(os.path.join(REPO, "client", "agent", "extensions"), os.path.join(agent, "team", "extensions"))
            json.dump(ARMS[arm][0], open(os.path.join(agent, "team", "research.json"), "w"))
        for i, q in enumerate(qs):
            for arm in (arms if i % 2 else arms[::-1]):                   # alternate which arm goes first
                if (model, q["id"], arm) in have: continue
                tag = "%s-%s-%s" % (mtag, q["id"], arm); work = os.path.join(out, "work", tag)
                shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
                env = {**os.environ, **net, "PI_SANDBOX_AGENT_DIR": os.path.join(out, "agent", mtag, arm)}
                events = os.path.join(out, "events", tag + ".jsonl"); os.makedirs(os.path.dirname(events), exist_ok=True)
                cmd = [sys.executable, os.path.join(REPO, "client", "team"), "run", "--json", "--timeout", str(a.timeout), "-p", "researcher",
                       "--events", events] + (["--bare"] if ARMS[arm][1] else ["--skill", "listed"]) + [PROMPT % q["question"]]
                print("== %s  %s" % (time.strftime("%H:%M"), tag), flush=True)
                t0 = time.time(); p = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True)
                try: r = json.loads(p.stdout.strip().splitlines()[-1])
                except (ValueError, IndexError): r = {"final": "", "error": (p.stderr or p.stdout)[-400:]}
                final = r.get("final") or ""; tools = r.get("tools") or {}
                answer = final.strip() or last_reply(events)
                row = {"model": model, "q": q["id"], "book": q["book"], "kind": q["kind"], "area": q.get("area"), "arm": arm,
                       "verdict": verdict(answer, q["patterns"]), "wall_s": round(time.time() - t0, 1), "turns": r.get("turns"),
                       "tokens_out": r.get("tokens_out"), "tokens_in": r.get("tokens_in"), "tools": tools,
                       "library_calls": sum(tools.get(t, 0) for t in ("web_search", "read_page")), "tripped": r.get("tripped"),
                       "final": final[-2000:], "said": answer[-4000:], "error": r.get("error") or (None if r.get("turns") else (r.get("stderr") or "")[-300:])}
                open(res_path, "a").write(json.dumps(row) + "\n")
                print("   %-9s %4.0fs  %s" % (row["verdict"], row["wall_s"], re.sub(r"\s+", " ", final)[:100]), flush=True)
    print("done; report: python3 bench/agents/knowledge_report.py " + a.out)


if __name__ == "__main__":
    main()
