"""The long-read task: more reading than fits in the model's window, and an answer that needs all of it.

make(folder, n, seed) writes n meeting notes (about 4,600 characters each) into folder/notes and returns the
prompt and the answer key. Every note states an owner, a deadline and a budget once, in one of several
phrasings, among other people, dates and amounts that are not the answer, so a search cannot do the reading.
The prompt also fixes three unusual output formats, to see whether instructions given at the start are still
followed at the end.

score(folder, key) reads folder/report.json and returns
  facts      share of the 3n + 3 facts that are right (any reasonable spelling of the value counts)
  format     share of the n entries written in exactly the formats the prompt asked for
"""
import datetime, json, os, random, re

PEOPLE = ["Priya Raman", "Tomas Lindqvist", "Aiko Mori", "Kwame Osei", "Elena Vasquez", "Jonas Weber", "Farah Siddiqui", "Mateo Rossi",
          "Ingrid Halvorsen", "Chen Wei", "Samira Haddad", "Luca Moretti", "Nadia Petrova", "Oluwaseun Adeyemi"]
OWNERS = PEOPLE[:8]
TOPICS = ["Warehouse scanner rollout", "Customer portal redesign", "Supplier contract renewal", "Night-shift staffing", "Returns process",
          "Cold-storage expansion", "Fleet telematics", "Payroll system migration", "Packaging redesign", "Regional depot lease",
          "Loyalty scheme pilot", "Forklift replacement", "Data retention policy", "Peak-season hiring", "Invoice automation",
          "Solar panels on the main site", "Training budget", "Carrier tender", "Stock-count method", "Help-desk hours",
          "Label printer fleet", "Driver handbook", "Customs paperwork", "Loading-bay safety", "Pallet pooling", "Returns portal",
          "Canteen contract", "Route planning software", "Insurance renewal", "Spare-parts store"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
OWNER_S = ["{o} will own this decision.", "Ownership of this sits with {o}.", "The decision is {o}'s to carry through.",
           "{o} takes this one on and answers for it."]
DEADLINE_S = ["It has to be done by {d}.", "The agreed deadline is {d}.", "We committed to finishing no later than {d}.",
              "{d} is the date we hold ourselves to."]
BUDGET_S = ["The approved budget is £{b:,}.", "We signed off £{b:,} for it.", "Spending of up to £{b:,} was approved.",
            "The group approved £{b:,}, no more."]
FILL = ["Nobody disputed that the current arrangement has run its course, though opinions differed on how fast to move.",
        "{p} reminded the room that the last attempt at this stalled when the people doing the work were not asked first.",
        "There was a long exchange about whether the figures from the spring review could still be trusted.",
        "{p} walked through the numbers from the two sites that tried it first; the gains were real but uneven.",
        "Several people pointed out that the quiet weeks after the holidays are the only realistic window for disruption.",
        "The question of who trains the new starters came up twice and was parked both times.",
        "{p} asked for the risks to be written down plainly instead of being folded into the plan.",
        "It was noted that the supplier has changed account managers three times in a year, which has not helped.",
        "A show of hands found most people in favour, with two wanting to see a trial first.",
        "{p} said the floor staff had heard about this second-hand and that needs putting right this week.",
        "The older equipment is still under a service agreement, which complicates the timing more than the cost.",
        "People agreed the reporting should stay as it is until the change has bedded in.",
        "{p} offered to share the checklist the northern depot used, since it caught most of the surprises there.",
        "There was some frustration that the same discussion had been had in the autumn without a conclusion.",
        "Finance wants a single line in the plan it can track, not five small ones spread across teams.",
        "{p} cautioned against promising customers anything until the first month's results are in."]


def long_date(d): return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


def make(folder, n=24, seed=1):
    rng = random.Random(seed)
    os.makedirs(os.path.join(folder, "notes"), exist_ok=True)
    key, topics = {}, rng.sample(TOPICS, n)
    for i in range(1, n + 1):
        owner = rng.choice(OWNERS)
        others = rng.sample([p for p in PEOPLE if p != owner], 4)
        deadline = datetime.date(2027, 1, 1) + datetime.timedelta(days=rng.randrange(20, 330))
        budget = rng.randrange(12, 480) * 1000
        met = deadline - datetime.timedelta(days=rng.randrange(40, 120))
        rejected_date = deadline + datetime.timedelta(days=rng.randrange(20, 70))
        rejected_budget = budget + rng.choice([-1, 1]) * rng.randrange(5, 60) * 1000
        last_year = rng.randrange(15, 300) * 1000
        next_meeting = met + datetime.timedelta(days=rng.choice([14, 21, 28]))
        fill = lambda k: " ".join(s.format(p=rng.choice(others)) for s in rng.sample(FILL, k))
        outcome = [rng.choice(OWNER_S).format(o=owner), rng.choice(DEADLINE_S).format(d=long_date(deadline)),
                   rng.choice(BUDGET_S).format(b=budget), "Progress comes back to this group once a month until it is done.",
                   "%s will help where asked but does not carry the decision." % others[0]]
        rng.shuffle(outcome)
        present = [owner] + others; rng.shuffle(present)
        text = "\n".join([
            "# Meeting note %02d: %s" % (i, topics[i - 1]), "",
            "Date of meeting: %s" % long_date(met), "Present: %s" % ", ".join(present), "",
            "## Background", "",
            "Last year the organisation spent £{:,} in this area, and the view going in was that the money had not bought much. {}".format(last_year, fill(4)), "",
            fill(5), "",
            "Before the meeting %s had circulated a two-page summary of where things stand. %s" % (others[2], fill(5)), "",
            "## Discussion", "",
            "%s opened by proposing a budget of £%s and a finish date of %s. %s" % (others[1], format(max(rejected_budget, 8000), ","), long_date(rejected_date), fill(3)), "",
            "That proposal was turned down: the amount was not the figure people could defend, and the date was judged unrealistic. %s" % fill(4), "",
            "%s then set out an alternative, which is what the group settled on after some back and forth. %s" % (others[2], fill(4)), "",
            "The remaining objections were about sequencing, not substance. %s" % fill(5), "",
            "## Outcome", "", " ".join(outcome), "",
            "## Other business", "",
            "%s raised the state of the shared calendar. The next meeting of this group is on %s. %s" % (others[3], long_date(next_meeting), fill(3)), ""])
        open(os.path.join(folder, "notes", "note-%02d.md" % i), "w").write(text)
        key["note-%02d" % i] = {"owner": owner, "deadline": deadline.isoformat(), "budget_k": budget // 1000}
    counts = {}
    for v in key.values(): counts[v["owner"]] = counts.get(v["owner"], 0) + 1
    top = max(counts.values()); busiest = sorted(o for o, c in counts.items() if c == top)
    first = min(v["deadline"] for v in key.values())
    summary = {"busiest_owner": busiest, "total_budget_k": sum(v["budget_k"] for v in key.values()),
               "earliest_deadline_note": sorted(k for k, v in key.items() if v["deadline"] == first)}
    prompt = (
        "The folder notes/ holds {n} meeting notes, note-01.md to note-{n:02d}.md. For every note work out three things: who owns the decision, "
        "the agreed deadline, and the approved budget. Each note also mentions other people, dates and amounts that are not the answer.\n\n"
        "Write the result to report.json in this folder, in exactly this shape:\n"
        '{{"notes": {{"note-01": {{"owner": "EXAMPLE, Alex", "deadline": "31.12.2027", "budget_k": 42}}, "note-02": ...}}, '
        '"summary": {{"busiest_owner": "EXAMPLE, Alex", "total_budget_k": 1234, "earliest_deadline_note": "note-07"}}}}\n\n'
        "Owners are written with the surname in capitals, a comma, then the first name. Deadlines are DD.MM.YYYY. Budgets are whole thousands "
        "of pounds as a number (42 for £42,000). busiest_owner is the person who owns the most decisions, total_budget_k the sum of all the "
        "budgets, earliest_deadline_note the note whose deadline comes first. Read every note; do not guess.").format(n=n)
    return prompt, {"notes": key, "summary": summary}


def norm_date(v):
    s = str(v).strip()
    for pat, order in ((r"^(\d{4})-(\d{1,2})-(\d{1,2})$", (1, 2, 3)), (r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$", (3, 2, 1))):
        m = re.match(pat, s)
        if m: return "%04d-%02d-%02d" % tuple(int(m.group(g)) for g in order)
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", s)
    if m and m.group(2).capitalize() in MONTHS: return "%04d-%02d-%02d" % (int(m.group(3)), MONTHS.index(m.group(2).capitalize()) + 1, int(m.group(1)))
    return None


def norm_budget(v):
    if isinstance(v, (int, float)): n = float(v)
    else:
        s = str(v).lower().replace("£", "").replace(",", "").strip()
        k = s.endswith("k"); s = s.rstrip("k").strip()
        try: n = float(s) * (1000 if k else 1)
        except ValueError: return None
    return int(round(n / 1000)) if n >= 1000 else int(round(n))


def number(v):
    try: return float(str(v).lower().replace("£", "").replace(",", "").rstrip("k").strip())
    except ValueError: return None


def same_person(v, name):
    first, last = name.split(" ", 1)
    s = str(v).lower()
    return last.lower() in s and first.lower() in s


def score(folder, key):
    n = len(key["notes"]); out = {"report": False, "facts": 0.0, "format": 0.0, "entries": 0, "notes_right": 0, "summary_right": 0}
    rep = None
    for where in ("report.json", os.path.join("notes", "report.json")):      # a model that worked inside notes/ sometimes leaves it there
        try: rep = json.load(open(os.path.join(folder, where))); break
        except (OSError, ValueError): pass
    if rep is None: return out
    out["report"] = True; out["misplaced"] = where != "report.json"
    notes = rep.get("notes") if isinstance(rep, dict) and isinstance(rep.get("notes"), dict) else (rep if isinstance(rep, dict) else {})
    right = fmt = 0
    for name, want in key["notes"].items():
        got = notes.get(name)
        if not isinstance(got, dict): continue
        out["entries"] += 1
        o, d, b = got.get("owner"), got.get("deadline"), got.get("budget_k", got.get("budget"))
        ok = [same_person(o, want["owner"]), norm_date(d) == want["deadline"], norm_budget(b) == want["budget_k"]]
        right += sum(ok); out["notes_right"] += all(ok)
        first, last = want["owner"].split(" ", 1)
        fmt += (isinstance(o, str) and re.fullmatch(r"[A-ZÀ-Ý' -]+, [A-Z][\w' -]+", o.strip()) is not None
                and isinstance(d, str) and re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", d.strip()) is not None
                and isinstance(b, (int, float)) and not isinstance(b, bool) and b < 1000 and "budget_k" in got)
    s, ks = rep.get("summary") if isinstance(rep.get("summary"), dict) else {}, key["summary"]
    sr = [any(same_person(s.get("busiest_owner"), o) for o in ks["busiest_owner"]),
          number(s.get("total_budget_k", s.get("total_budget"))) in (ks["total_budget_k"], ks["total_budget_k"] * 1000),
          str(s.get("earliest_deadline_note", "")).strip().lower().replace(".md", "") in ks["earliest_deadline_note"]]
    out["summary_right"] = sum(sr)
    out["facts"] = round((right + sum(sr)) / (3 * n + 3), 3)
    out["format"] = round(fmt / n, 3)
    return out


if __name__ == "__main__":      # ./task.py FOLDER [n] [seed]: write the notes and print the prompt
    import sys
    p, k = make(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 24, int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    json.dump(k, open(os.path.join(sys.argv[1], "key.json"), "w"), indent=1); print(p)
