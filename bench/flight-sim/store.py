#!/usr/bin/env python3
"""Copy finished runs into a results folder for the repository: what the model wrote, result.json and the
event log (messages, tool calls and their results; streaming repeats and screenshots are dropped). Gzip the
event logs afterwards if they are large: gzip -9 results-page-check/*/*/events.jsonl Left out: Pi's settings and session files, and any copy of three.js the model made (2 MB each);
where those copies were is recorded in result.json so judge.py can put them back.

  ./store.py --from ~/flightsim-runs --to results-page-check --three three
"""
import argparse, json, os, shutil

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--from", dest="src", required=True); ap.add_argument("--to", required=True); ap.add_argument("--three", required=True)
a = ap.parse_args()
lib = {}
for root, _, names in os.walk(a.three):
    for n in names:
        p = os.path.join(root, n); lib[(n, os.path.getsize(p))] = os.path.relpath(p, a.three)
for model in sorted(os.listdir(a.src)):
    for run in sorted(os.listdir(os.path.join(a.src, model))) if os.path.isdir(os.path.join(a.src, model)) else []:
        s, d = os.path.join(a.src, model, run), os.path.join(a.to, model, run)
        if not os.path.exists(os.path.join(s, "result.json")): continue
        shutil.rmtree(d, ignore_errors=True); os.makedirs(os.path.join(d, "work"))
        res = json.load(open(os.path.join(s, "result.json")))
        copies, files = [], []
        for root, dirs, names in os.walk(os.path.join(s, "work")):
            dirs[:] = [x for x in dirs if x not in ("node_modules", ".git")]
            for n in names:
                p = os.path.join(root, n); rel = os.path.relpath(p, os.path.join(s, "work"))
                if n.startswith(".shot"): continue
                if (n, os.path.getsize(p)) in lib: copies.append({"path": rel, "source": lib[(n, os.path.getsize(p))]}); continue
                files.append({"path": rel, "bytes": os.path.getsize(p)})
                os.makedirs(os.path.dirname(os.path.join(d, "work", rel)), exist_ok=True); shutil.copy2(p, os.path.join(d, "work", rel))
        res["files"], res["three_copies"] = files, copies
        json.dump(res, open(os.path.join(d, "result.json"), "w"), indent=2)
        if os.path.exists(os.path.join(s, "events.jsonl")):
            with open(os.path.join(s, "events.jsonl")) as f, open(os.path.join(d, "events.jsonl"), "w") as out:
                for line in f:                          # screenshots are large and already described in the text beside them
                    e = json.loads(line)
                    if e.get("type") in ("turn_end", "tool_execution_update", "message_update"): continue      # repeats of what the other events hold
                    for part in ((e.get("result") or {}).get("content") or []) if isinstance(e.get("result"), dict) else []:
                        if isinstance(part, dict) and part.get("type") == "image": part["data"] = "(screenshot left out)"
                    for part in ((e.get("message") or {}).get("content") or []) if isinstance(e.get("message"), dict) and isinstance((e.get("message") or {}).get("content"), list) else []:
                        if isinstance(part, dict) and part.get("type") == "image": part["data"] = "(screenshot left out)"
                    out.write(json.dumps(e) + "\n")
        print("stored %s/%s: %d files, %d library copies left out" % (model, run, len(files), len(copies)))
