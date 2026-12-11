#!/usr/bin/env python3
"""How well does a request reach the right expert?   python3 bench/agents/routing.py [--split tune|test|all] [--json FILE]

Compares ways of choosing a profile for a request, on requests written the way people type them (terse, misspelt,
sometimes touching two fields). None of them uses the 35B, so this runs while the GPU is busy:

  rules        each profile's keyword patterns; most distinct hits wins, a tie or no hit is "no answer"
  laya         the decision model reads every profile's one-line `route` text and picks one (or none)
  laya+rules   what `team route` does: the decision model when it is confident, else the rules, else its guess
  embed        nearest example: every profile's `route` line and example requests are embedded once
               (qwen3-embedding:0.6b on the CPU); the request goes to the profile of the closest one
  embed>laya   the closest three profiles by embedding, then the decision model chooses among those three.
  shortlist    the closest three by embedding; among them the decision model when it is confident, else the keyword
               rules if they name one of the three, else the closest one if it is close enough, else no answer.
               The two shortlist methods are the ones that scale: the decision model can read about twenty options,
               a library can hold hundreds

Requests labelled with a profile that is not installed are left out, so the set can run ahead of the library.
"none" requests (small talk, things no profile covers) should get no profile. Thresholds are chosen on the tune half
and reported on the test half.
"""
import argparse, importlib.machinery, importlib.util, json, math, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
EMBED_URL = os.environ.get("PI_TEAM_EMBED_URL", "http://127.0.0.1:11435/api/embed")
EMBED_MODEL = os.environ.get("PI_TEAM_EMBED_MODEL", "qwen3-embedding:0.6b")
SIM, LEAD = 0.5, 0.0

R = """
developer | the login test fails since yesterdays merge, find out why and fix it
developer | add a --dry-run flag to the sync script
developer | refactor the parser into smaller functions, keep behaviour the same
developer | why does this function return None when the list is empty
developer | write unit tests for the date helpers
developer | port this bash script to python
developer | theres a memory leak in the worker loop somewhere
developer | make the cli print a progress bar
researcher | what do studies say about four day work weeks, with sources
researcher | find out who makes the cheapest lifepo4 cells and cite where you got it
researcher | compare the three main approaches to retrieval augmented generation, cite papers
researcher | is there evidence that standing desks reduce back pain
researcher | summarise what is known about the 2021 texas grid failure causes, sources pls
researcher | which countries ban glyphosate and since when
researcher | literature review on small language models for tool calling
researcher | look up the history of the metric system adoption in the uk and give references
project-manager | break the office move into tasks and tell me the order
project-manager | we need to ship the mobile app by march, make a plan
project-manager | whats blocked on the website relaunch and who owns it
project-manager | turn these meeting notes into a task list with owners and checks
project-manager | give me a status report for the data migration project
project-manager | split this goal into steps that can be checked: launch the newsletter
project-manager | what should we do first, second, third for the product launch
project-manager | make a work breakdown for building the garden shed incl dependencies
security | is this express app vulnerable to xss
security | semgrep flagged 14 issues, which are real
security | check the repo for leaked api keys and passwords
security | audit the upload handler for path traversal
security | can someone bypass the auth check in middleware.py
security | threat model for our webhook receiver
security | review this php for sql injection and patch it
security | are our dependencies affected by known cves, check the lockfile
data-scientist | heres orders.csv, which region grew fastest and is it significant
data-scientist | train a model to predict churn from this table and tell me how good it is
data-scientist | clean up this messy spreadsheet export and give me monthly averages
data-scientist | did variant b really beat variant a in the experiment data
data-scientist | find outliers in the sensor readings file
data-scientist | is there a correlation between ad spend and signups in this dataset
data-scientist | fit a regression on house prices and report the validation error
data-scientist | cluster these customers by behaviour from the csv
finance | whats the operating margin of this company from its annual report
finance | compute net debt to ebitda from the 10-k
finance | compare return on equity of these two firms over three years
finance | did free cash flow cover the dividend last year according to the filing
finance | backtest a simple momentum factor with transaction costs
finance | what is the book value per share in the 2025 report
finance | work out the revenue cagr from the filings
finance | is the companys interest coverage getting worse, use the statements
cryptography | how should i store user passwords in this python app
cryptography | implement hkdf and check it against the rfc vectors
cryptography | is it ok to use md5 to sign our api requests
cryptography | review how we generate session tokens
cryptography | write a totp verifier compatible with authenticator apps
cryptography | our hmac check uses == is that a problem
cryptography | derive two separate keys from one master secret properly
cryptography | which hash and how many iterations for pbkdf2 these days
electronics | what resistor do i need for a red led on 5 volts
electronics | will this regulator overheat dropping 12v to 3.3v at 400 ma
electronics | design a voltage divider to read a 12v battery with a 3.3v adc
electronics | how long will a 2000 mah battery run my sensor that sleeps most of the time
electronics | pick pull up resistors for an i2c bus with 200 pf
electronics | rc low pass filter for 1 khz, which parts
electronics | whats the current through r3 in this resistor network
electronics | can a gpio pin drive this relay directly
mathematician | how many ways can 8 people sit at a round table if two refuse to sit together
mathematician | probability that at least two of five dice show the same number
mathematician | prove or disprove: n squared plus n plus 41 is always prime
mathematician | solve this system of three linear equations exactly
mathematician | last three digits of 7 to the power 2026
mathematician | find all integer solutions of 3x + 5y = 1 with x between 0 and 50
mathematician | expected number of coin flips until two heads in a row
mathematician | is the sum of the first n odd numbers always a square, show it
database | write a sql query for the top three products per category by revenue
database | this query double counts orders after i joined the payments table
database | the report is slow, which index should i add
database | migrate the customers table into customers and addresses without losing rows
database | why does not in return nothing when the subquery has nulls
database | sqlite query for monthly totals from the events table
database | add a foreign key and clean up the orphan rows first
database | normalise this table design, its got repeated city names
sysadmin | write a script that deletes all but the newest 7 backups
sysadmin | the disk is full on the server, find what is eating it
sysadmin | cron line for every weekday at half past two at night
sysadmin | look at the nginx error log and tell me when the 502s started
sysadmin | fix the permissions under /srv/app so the group can read but not write
sysadmin | split 10.20.0.0/22 into four subnets for the departments
sysadmin | backup script with tar that skips the cache folders
sysadmin | why does my systemd service keep restarting
accountant | post the journal entries for these invoices and give me a trial balance
accountant | reconcile the bank statement with our cash book
accountant | depreciation schedule for the new van, straight line over five years
accountant | how much vat do we owe this month from these invoices
accountant | age the receivables as of end of june
accountant | book the accrual for the unpaid electricity bill
accountant | the trial balance doesnt balance, find the entry thats wrong
accountant | record the prepaid insurance and release one month
none | hi
none | thanks that worked
none | whats your name
none | tell me a joke
none | good morning, how are you today
none | write a poem about autumn
none | what time is it in tokyo
none | translate good evening into italian
none | recommend a film for tonight
none | ok
none | can you speak dutch
none | what can you do
"""
REQUESTS = []
_seen = {}
for line in R.strip().splitlines():
    label, text = [x.strip() for x in line.split("|", 1)]
    _seen[label] = _seen.get(label, 0) + 1
    REQUESTS.append({"label": label, "text": text, "split": "tune" if _seen[label] % 2 else "test"})


def team():
    ld = importlib.machinery.SourceFileLoader("team", os.path.join(REPO, "client", "team"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("team", ld)); ld.exec_module(m); return m


def embed(texts):
    out = []
    for i in range(0, len(texts), 32):
        body = json.dumps({"model": EMBED_MODEL, "input": texts[i:i + 32], "options": {"num_gpu": 0, "num_ctx": 2048}, "keep_alive": "10m"}).encode()
        with urllib.request.urlopen(urllib.request.Request(EMBED_URL, body, {"Content-Type": "application/json"}), timeout=300) as f:
            out += json.load(f)["embeddings"]
    return [[x / (math.sqrt(sum(y * y for y in v)) or 1.0) for x in v] for v in out]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="test"); ap.add_argument("--json"); ap.add_argument("--no-embed", action="store_true")
    a = ap.parse_args()
    T = team(); os.environ.setdefault("PI_TEAM_HOME", os.path.join(REPO, "client", "agent", "team"))
    env = T.Env(True); profs = [T.load_profile(env, n) for n in T.profile_names(env)]; names = [p["name"] for p in profs]
    reqs = [r for r in REQUESTS if r["label"] in names or r["label"] == "none"]
    print("%d profiles: %s\n%d requests (%d tune, %d test); %d left out because their profile is not installed" % (
        len(names), ", ".join(names), len(reqs), sum(r["split"] == "tune" for r in reqs), sum(r["split"] == "test" for r in reqs), len(REQUESTS) - len(reqs)))
    routes = {p["name"]: p["route"] for p in profs}
    t0 = time.time()
    for r in reqs:
        r["rules"] = T.route_rules(profs, r["text"])[0]
        ans = T.decide(r["text"], {"profile": {"type": "choice", "instructions": "Which kind of specialist should handle this request?", "criteria": {**routes, "none": None}}})
        pick = (ans or {}).get("profile") or {}; r["laya"], r["laya_conf"] = pick.get("choice"), pick.get("confidence", 0.0)
    laya_s = (time.time() - t0) / len(reqs)
    have_embed = not a.no_embed
    if have_embed:
        try:
            ref, owner = [], []
            for p in profs:
                for text in [p["route"]] + p["examples"]: ref.append(text); owner.append(p["name"])
            for text in T.NOT_A_TASK: ref.append(text); owner.append("none")          # what `team route` treats as conversation
            t0 = time.time(); E = embed(ref); Q = embed([r["text"] for r in reqs]); embed_s = (time.time() - t0) / (len(ref) + len(reqs))
            for r, q in zip(reqs, Q):
                best = {}
                for e, o in zip(E, owner): best[o] = max(best.get(o, -1.0), sum(x * y for x, y in zip(q, e)))
                rank = sorted(best.items(), key=lambda kv: -kv[1]); r["chat"] = rank[0][0] == "none"
                rank = [x for x in rank if x[0] != "none"]; r["embed"], r["embed_sim"], r["top3"] = rank[0][0], rank[0][1], [n for n, _ in rank[:3]]
                r["lead"] = rank[0][1] - (rank[1][1] if len(rank) > 1 else 0.0)        # how far the closest is ahead of the next
                ans = T.decide(r["text"], {"profile": {"type": "choice", "instructions": "Which kind of specialist should handle this request?", "criteria": {**{n: routes[n] for n in r["top3"]}, "none": None}}})
                pick = (ans or {}).get("profile") or {}; r["two"], r["two_conf"] = pick.get("choice"), pick.get("confidence", 0.0)
        except Exception as e:
            print("embedding model not reachable (%s); skipping the two embedding methods" % e); have_embed = False

    def answer(r, method, th):
        if method == "rules": return r["rules"]
        if method == "laya": return r["laya"] if r["laya"] != "none" and r["laya_conf"] >= th else None
        if method == "laya+rules":
            if r["laya"] and r["laya"] != "none" and r["laya_conf"] >= th: return r["laya"]
            return r["rules"] or (r["laya"] if r["laya"] != "none" else None)
        if method == "embed": return r["embed"] if r["embed_sim"] >= th else None
        if method == "embed>laya": return r["two"] if r["two"] != "none" and r["two_conf"] >= th else None
        if method == "shortlist":
            if r["chat"]: return None
            if len(r["text"].split()) < 3 and not r["rules"]: return None          # as `team route` does
            if r["two"] and r["two"] != "none" and r["two_conf"] >= th: return r["two"]
            if r["rules"] in r["top3"]: return r["rules"]
            return r["embed"] if r["embed_sim"] >= SIM and r["lead"] >= LEAD else None

    def score(rows, method, th):
        right = sum((answer(r, method, th) or "none") == r["label"] for r in rows)
        wrong = sum(1 for r in rows if answer(r, method, th) not in (None, r["label"]))          # sent to the wrong expert: the costly kind
        return right, wrong

    grids = {"rules": [0], "laya": [0, .2, .3, .4, .45, .5, .6, .7], "laya+rules": [.3, .4, .45, .5, .6, .7, .8],
             "embed": [0, .3, .4, .45, .5, .55, .6, .65, .7], "embed>laya": [0, .2, .3, .4, .5, .6, .7], "shortlist": [.3, .4, .5, .6, .7, .8]}
    tune = [r for r in reqs if r["split"] == "tune"]; rows = reqs if a.split == "all" else [r for r in reqs if r["split"] == a.split]
    print("\n%-11s %9s  %-8s %-13s %-13s %s" % ("method", "threshold", "right", "wrong expert", "no answer", "(on the %s half; threshold chosen on the tune half)" % a.split))
    result = {}
    global SIM, LEAD
    for m in ["rules", "laya", "laya+rules"] + (["embed", "embed>laya", "shortlist"] if have_embed else []):
        th = max(grids[m], key=lambda t: (score(tune, m, t)[0] - score(tune, m, t)[1], -t))
        if m == "shortlist":                 # also choose, on the tune half, when the closest example alone is trusted
            best = (-1, None)
            for th_ in grids[m]:
                for SIM in (.5, .55, .6, .65, .7):
                    for LEAD in (0, .05, .08, .1, .15, .2):
                        v = score(tune, m, th_)[0] - score(tune, m, th_)[1]
                        if (v, th_, LEAD, SIM) > (best[0],) + (best[1] or (0, 0, 0))[:1] + (best[1] or (0, 0, 0))[2:] + (best[1] or (0, 0, 0))[1:2]: best = (v, (th_, SIM, LEAD))   # ties go to the stricter setting
            th, SIM, LEAD = best[1]; print("            shortlist: closest example trusted at similarity %.2f with a lead of %.2f" % (SIM, LEAD))
        right, wrong = score(rows, m, th); real = [r for r in rows if r["label"] != "none"]
        silent = sum(1 for r in real if answer(r, m, th) is None)
        print("%-11s %9.2f  %3d/%-4d %3d           %3d of %d real requests" % (m, th, right, len(rows), wrong, silent, len(real)))
        result[m] = {"threshold": th, "right": right, "of": len(rows), "wrong_expert": wrong, "no_answer": silent}
    if have_embed:
        real = [r for r in rows if r["label"] != "none"]
        print("\nright profile among the closest three by embedding: %d of %d" % (sum(r["label"] in r["top3"] for r in real), len(real)))
        print("seconds per request: decision model %.2f, embedding %.2f" % (laya_s, embed_s))
    best = "shortlist" if have_embed else "laya+rules"
    miss = [r for r in rows if (answer(r, best, result[best]["threshold"]) or "none") != r["label"]]
    if miss:
        print("\nmissed by %s:" % best)
        for r in miss[:20]: print("  %-16s -> %-16s %s" % (r["label"], answer(r, best, result[best]["threshold"]) or "none", r["text"][:80]))
    if a.json: json.dump({"profiles": names, "results": result, "split": a.split}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
