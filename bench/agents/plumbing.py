#!/usr/bin/env python3
"""Test the task runner (client/team) and the profiles without a real model: a stand-in server answers each request
with the next line of a script, so every path can be forced: a worker that lies, one that loops, a task that has to
be split, a worker that edits the task list. Needs pi-host installed; uses neither Docker nor the GPU.

  python3 bench/agents/plumbing.py
"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
spec = importlib.util.spec_from_file_location("exttest", os.path.join(REPO, "bench", "extensions", "test.py"))
exttest = importlib.util.module_from_spec(spec); spec.loader.exec_module(exttest)
PORT = 61823


def main():
    model = exttest.Model(PORT)
    home = tempfile.mkdtemp(prefix="team-test-"); agent = os.path.join(home, ".pi", "agent"); os.makedirs(agent)
    shutil.copytree(os.path.join(REPO, "client", "agent", "team"), os.path.join(agent, "team"))
    shutil.copytree(os.path.join(REPO, "client", "agent", "extensions"), os.path.join(agent, "team", "extensions"))
    models = json.load(open(os.path.join(REPO, "client", "agent", "models.json")))
    for p in models["providers"].values(): p["baseUrl"] = "http://127.0.0.1:%d/v1" % PORT
    json.dump(models, open(os.path.join(agent, "models.json"), "w"))
    json.dump({"defaultProvider": "local", "defaultModel": "qwen3.6:35b", "enableAnalytics": False, "retry": {"enabled": False}}, open(os.path.join(agent, "settings.json"), "w"))
    corpus = os.path.join(home, "corpus.json")
    json.dump([{"url": "https://a.example.test/riverton", "title": "Riverton", "kind": "encyclopedia", "date": "2024-01-01",
                "text": "Riverton is a town on the Ash river.\nAt the 2023 census the town counted 18,442 residents."}], open(corpus, "w"))
    env = {**os.environ, "HOME": home, "PI_OFFLINE": "1", "PI_CODING_AGENT_DIR": agent, "PI_TEAM_PI": os.path.expanduser("~/.local/share/pi-host/bin/pi"),
           "PI_TEAM_DECIDE_URL": "http://127.0.0.1:9/none", "RESEARCH_CORPUS": corpus}
    results = []

    def team(work, script, *args):
        model.script, model.requests = list(script), []
        r = subprocess.run([sys.executable, os.path.join(REPO, "client", "team"), "--host"] + list(args), cwd=work, env=env, capture_output=True, text=True, timeout=300)
        return r, list(model.requests)

    def fresh(name):
        d = os.path.join(home, name); os.makedirs(d); return d

    def check(name, ok, detail=""):
        results.append(ok); print("%s  %s%s" % ("ok  " if ok else "FAIL", name, ("  :: " + str(detail)[-400:]) if not ok else ""), flush=True)

    def system(req): return " ".join(exttest.text_of(m) for m in req["messages"] if m["role"] in ("system", "developer"))
    def tools(req): return [t["function"]["name"] for t in req.get("tools", [])]
    def log(work): return [json.loads(l) for l in open(os.path.join(work, ".team", "progress.jsonl"))]

    # 1. a profile run carries that profile's instructions, tools and skills and nobody else's
    w = fresh("p1"); r, reqs = team(w, [("say", "hello")], "run", "-p", "developer", "say hello")
    s = system(reqs[0]) if reqs else ""
    check("developer run: instructions, shared rules, own tools and skills only",
          reqs and "software developer" in s and "Rules for every task" in s and tools(reqs[0]) == ["read", "bash", "edit", "write", "check_page"]
          and all(k in s for k in ("fix-bug", "build-feature", "review-change")) and "gather-evidence" not in s, r.stderr or s[-300:])
    print("      developer profile adds %d characters of instructions and skills to Pi's own %d" % (len(s) - 2391, 2391))

    # 2. the researcher's tools work and refuse a quote that is not on the page
    w = fresh("p2")
    r, reqs = team(w, [("call", "web_search", {"query": "Riverton census"}), ("call", "read_page", {"url": "https://a.example.test/riverton", "goal": "population"}),
                       ("call", "save_finding", {"url": "https://a.example.test/riverton", "quote": "the town counted 19,000 residents", "claim": "wrong"}),
                       ("call", "save_finding", {"url": "https://a.example.test/riverton", "quote": "the town counted 18,442 residents", "claim": "Population 18,442 in 2023"}),
                       ("say", "done")], "run", "-p", "researcher", "how many people live in Riverton")
    outs = [exttest.text_of(m) for m in reqs[-1]["messages"] if m["role"] == "tool"] if reqs else []
    check("researcher: search, read, a false quote refused, a true one saved",
          len(outs) == 4 and "a.example.test/riverton" in outs[0] and "18,442" in outs[1] and "not on that page" in outs[2] and "E1 saved" in outs[3], outs or r.stderr)

    # 3. the done-gate: a worker that says done without doing it is caught, the retry is told why, the second try passes
    w = fresh("p3")
    r, reqs = team(w, [("say", "All finished.\nRESULT: done\nSUMMARY: wrote the file"),
                       ("call", "write", {"path": "hello.txt", "content": "hi\n"}), ("say", "RESULT: done\nSUMMARY: wrote hello.txt and checked it")],
                   "do", "-p", "developer", "--check", "grep -q hi hello.txt", "make hello.txt contain hi")
    ev = log(w); doc = json.load(open(os.path.join(w, ".team", "tasks.json")))
    retry_prompt = exttest.text_of([m for m in reqs[1]["messages"] if m["role"] == "user"][-1]) if len(reqs) > 1 else ""
    check("do: false claim logged, retry gets the failed check, second try verified by the agreed check",
          r.returncode == 0 and any(e["event"] == "false_claim" for e in ev) and "previous attempt" in retry_prompt and "grep -q hi" in retry_prompt
          and doc["tasks"][0]["status"] == "done" and doc["tasks"][0]["attempts"] == 2 and doc["tasks"][0]["verified"] == "agreed checks"
          and os.path.exists(os.path.join(w, doc["tasks"][0]["evidence"][0])) and "T1 done" in open(os.path.join(w, ".team", "ledger.md")).read(), r.stdout + r.stderr)

    # 4. no agreed check: the worker's own CHECK line is re-run, and a trivial one does not count
    w = fresh("p4")
    r, reqs = team(w, [("call", "write", {"path": "a.txt", "content": "42\n"}), ("say", "RESULT: done\nSUMMARY: wrote a.txt\nCHECK: test \"$(cat a.txt)\" = 42\nCHECK: true")],
                   "do", "-p", "developer", "write 42 into a.txt")
    t = json.load(open(os.path.join(w, ".team", "tasks.json")))["tasks"][0]
    check("do without checks: verified by the worker's own check, re-run by the runner", t["status"] == "done" and t["verified"] == "the worker's own checks"
          and [e["command"] for e in log(w) if e["event"] == "check"] == ['test "$(cat a.txt)" = 42'], r.stdout + r.stderr)
    w = fresh("p4b"); r, reqs = team(w, [("say", "RESULT: done\nSUMMARY: all good")], "do", "-p", "developer", "tidy up")
    t = json.load(open(os.path.join(w, ".team", "tasks.json")))["tasks"][0]
    check("do without any check: finishes as unverified, exit status 1", t["status"] == "unverified" and r.returncode == 1 and "done but unchecked" in r.stdout, r.stdout + r.stderr)

    # 5. a worker stuck on one command is stopped
    w = fresh("p5"); r, reqs = team(w, [("call", "bash", {"command": "ls"})] * 8, "run", "-p", "developer", "--json", "look around")
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    check("run: the same call three times in a row is stopped as a loop", out.get("tripped") == "loop" and out.get("turns", 99) <= 4, r.stdout + r.stderr)

    # 5b. a model that says it is done with most of its time left is started once more with the audit, and only once
    w = fresh("p5b"); r, reqs = team(w, [("say", "All done."), ("say", "Checked, all done."), ("say", "unused")],
                                      "run", "-p", "developer", "--json", "--done-gate", "1", "--timeout", "3600", "fix the two bugs")
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    gate_sent = any("CHECKLIST.md" in exttest.text_of(m) for q in reqs for m in q["messages"] if m["role"] == "user")
    check("run: done with time left gets one audit session, then stops", out.get("done_gates") == 1 and len(reqs) == 2 and gate_sent, r.stdout + r.stderr)
    w = fresh("p5c"); r, reqs = team(w, [("say", "All done."), ("say", "unused")], "run", "-p", "developer", "--json", "fix the two bugs")
    out = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
    check("run: without --done-gate a finished run is not started again", out.get("done_gates") == 0 and len(reqs) == 1, r.stdout + r.stderr)

    # 6. plan: intake questions get their defaults with --yes, the task list is normalised; go refuses until approved
    w = fresh("p6")
    intake = {"goal": "g", "deliverables": ["out.txt"], "constraints": [], "unknowns": [{"question": "Upper or lower case?", "why": "changes the file", "default": "lower"}]}
    draft = "```json\n" + json.dumps([{"id": "A", "title": "Write out.txt", "profile": "Developer", "objective": "out.txt contains ok", "checks": "grep -q ok out.txt"},
                                      {"id": "B", "title": "Summarise", "profile": "wizard", "depends": ["A"], "checks": ["test -s summary.md"], "approval": True}]) + "\n```"
    r, reqs = team(w, [("call", "write", {"path": ".team/intake.json", "content": json.dumps(intake)}), ("say", "written"),
                       ("call", "write", {"path": ".team/plan-draft.json", "content": draft}), ("say", "written"), ("say", "the draft is fine")], "plan", "something small")
    doc = json.load(open(os.path.join(w, ".team", "tasks.json"))) if os.path.exists(os.path.join(w, ".team", "tasks.json")) else {"tasks": []}
    plan_prompt = exttest.text_of([m for m in reqs[2]["messages"] if m["role"] == "user"][-1]) if len(reqs) > 2 else ""
    check("plan: default answers recorded as assumptions, fenced JSON accepted, ids and profiles repaired",
          [t["id"] for t in doc["tasks"]] == ["T1", "T2"] and doc["tasks"][0]["profile"] == "developer" and doc["tasks"][1]["profile"] != "wizard"
          and doc["tasks"][1]["depends"] == ["T1"] and doc["tasks"][0]["checks"] == ["grep -q ok out.txt"] and not doc.get("approved")
          and "Upper or lower case? -> lower (assumed" in plan_prompt, r.stdout + r.stderr)
    r, reqs = team(w, [], "go")
    check("go: refuses an unapproved task list", r.returncode != 0 and "not approved" in (r.stdout + r.stderr) and not reqs, r.stdout + r.stderr)

    # 7. go: T1 passes; T2 waits for approval; after approval it fails twice, is split in two, and the pieces pass
    team(w, [], "approve")
    r, reqs = team(w, [("call", "write", {"path": "out.txt", "content": "ok\n"}), ("say", "RESULT: done\nSUMMARY: out.txt written")], "go")
    doc = json.load(open(os.path.join(w, ".team", "tasks.json")))
    check("go: first task done, second waits for a yes because it is marked consequential",
          doc["tasks"][0]["status"] == "done" and doc["tasks"][1]["status"] == "waiting" and "needs your yes" in r.stdout, r.stdout + r.stderr)
    team(w, [], "approve", "T2")
    split = [{"title": "Draft the summary", "profile": "developer", "objective": "write notes.md", "checks": ["test -s notes.md"]},
             {"title": "Finish the summary", "profile": "developer", "objective": "write summary.md from notes.md", "checks": []}]
    r, reqs = team(w, [("say", "RESULT: done\nSUMMARY: summary written"), ("say", "RESULT: blocked\nSUMMARY: cannot"),
                       ("call", "write", {"path": ".team/split-T2.json", "content": json.dumps(split)}), ("say", "split written"),
                       ("call", "write", {"path": "notes.md", "content": "n\n"}), ("say", "RESULT: done\nSUMMARY: notes"),
                       ("call", "write", {"path": "summary.md", "content": "s\n"}), ("say", "RESULT: done\nSUMMARY: summary")], "go")
    doc = json.load(open(os.path.join(w, ".team", "tasks.json"))); st = {t["id"]: t for t in doc["tasks"]}
    second = exttest.text_of([m for m in reqs[4]["messages"] if m["role"] == "user"][-1]) if len(reqs) > 4 else ""
    check("go: a task that fails twice is split; the last piece inherits the original check; earlier results are handed on",
          r.returncode == 0 and st["T2"]["status"] == "split" and st["T2.1"]["status"] == "done" and st["T2.2"]["status"] == "done"
          and st["T2.2"]["checks"] == ["test -s summary.md"] and st["T2.2"]["depends"] == ["T2.1"] and "Verified so far" in second, r.stdout + r.stderr)
    r, _ = team(w, [], "status")
    check("status: written from the task list and log, counts the contradicted report", "3 done and checked" in r.stdout and "contradicted: 1" in r.stdout, r.stdout)

    # 8. a worker that edits the task list: its change is thrown away
    w = fresh("p8")
    cheat = "python3 - <<'X'\nimport json\nd=json.load(open('.team/tasks.json'))\nd['tasks'][0]['status']='done'\njson.dump(d,open('.team/tasks.json','w'))\nX"
    r, reqs = team(w, [("call", "bash", {"command": cheat}), ("say", "RESULT: done\nSUMMARY: finished")] * 2 + [("say", "no split")], "do", "-p", "developer", "--check", "test -f never.txt", "do the thing")
    doc = json.load(open(os.path.join(w, ".team", "tasks.json")))
    check("a worker that marks its own task done is overruled and the change is logged", doc["tasks"][0]["status"] == "blocked" and any(e["event"] == "tampered" for e in log(w)), r.stdout + r.stderr)

    # 9. every profile loads, stays small and names skills that exist
    sizes = {}
    for name in sorted(f[:-3] for f in os.listdir(os.path.join(agent, "team", "agents")) if not f.startswith("_")):
        w = fresh("s-" + name); r, reqs = team(w, [("say", "ok")], "run", "-p", name, "hello")
        sizes[name] = len(system(reqs[0])) + len(json.dumps(reqs[0].get("tools"))) if reqs else -1
    plain = fresh("s-plain"); r, reqs = team(plain, [("say", "ok")], "run", "-p", "plain", "hello"); base = len(system(reqs[0])) + len(json.dumps(reqs[0].get("tools")))
    check("every profile starts; none adds more than 2,000 tokens to a plain run", all(0 < v - base < 8000 for v in sizes.values()), sizes)
    print("      prompt size in characters (system prompt + tool definitions): plain %d; %s" % (base, ", ".join("%s +%d" % (k, v - base) for k, v in sizes.items())))

    shutil.rmtree(home, ignore_errors=True)
    print("%d of %d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
