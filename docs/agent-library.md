# The expert library

A library of expert profiles for the local model, run by `pi-team`. Everything in it works with the network off:
the model, the routing models, the helper scripts and the checks are all local.

    pi-team profiles                  the experts, by field, with their status
    pi-team run "request"             pick the expert for the request and run it (-p NAME to choose yourself)
    pi-team plan "goal"  /  go        break a goal into checked tasks, then run them one by one
    pi-team route "request"           show which expert a request would go to, and why
    pi-team lint                      check every profile against the rules below

Add `--host` to run on this machine directly instead of in the sandbox.

For a job that will take an hour or more, add `--resume N --timeout SECONDS --max-turns N`: when a reply is cut off
for length the run starts again from the files in the folder, up to N times inside the same budget. A run is stopped
as looping when the same call is made three times in a row, or four times with no file changed in between; running
the tests again after an edit does not count. [long-builds.md](long-builds.md) explains why, with the measurements.

Optional tools image: `PI_TOOLS=1 ./client/install.sh` also builds `pi-sandbox:tools` (numpy, pandas, scipy,
scikit-learn, Semgrep with its standard rules kept in the image, Bandit, gitleaks; about 1.1 GB more). Profiles that
name it in their header (`image: pi-sandbox:tools`: data-scientist and security) use it when it exists and fall back
to the plain sandbox and the standard library when it does not. `PI_SANDBOX_IMAGE=pi-sandbox:tools pi` gives plain Pi
the same tools. The benchmarks pin one image for every arm (`run.py --image`), so a profile is never credited with
what the tools did.

## What an expert is

Not a persona. Telling a model it is a world-class cryptographer does not make it one, and the studies behind this
design found that role-play and long instructions do not raise task success (see
[the orchestration report](research/local-multi-agent-orchestration.md) and the notes under `research/experts/`). What does help is small and concrete,
so an expert here is exactly four things:

| Part | Where | Limit |
|---|---|---|
| A procedure: the order of work for the field and the rules that carry numbers | `client/agent/team/agents/NAME.md` | 350 words |
| At most three skills: step-by-step recipes for the field's commonest jobs | `team/skills/NAME/*/SKILL.md` | 450 words each |
| Helper scripts that hold the field's knowledge as code: formulas, test vectors, checkers | `team/skills/NAME/*/scripts/` | standard library only |
| A task set that measures whether the expert beats the plain model | `bench/agents/suites/NAME.py` | 6 tasks, hidden checks |

An expert is strongest where something can be run to check the answer (a test vector, a recomputed circuit, a query
against a second database). Where nothing can be checked (medical or legal judgement), it can organise and compute,
and it must say what it could not verify.

## How the context stays small

The model has a 32,000-token window, so the library is built so that almost none of it is in the window at once.

1. **One expert at a time.** A request is routed to one profile, and only that profile's text is loaded: 900 to
   1,500 tokens on top of plain Pi, whether the library holds six experts or six hundred.
2. **Skills are listed, not loaded.** The model sees one line per skill and reads a skill's page only when it needs it.
3. **Knowledge lives in scripts.** `formulas.py calc NAME k=v` costs a line of output; the same formulas as prose
   would sit in the window all session. Scripts are run, not read.
4. **Tool output is budgeted in tokens** by the proxy ([architecture](architecture.md)): old output is replaced by
   one-line stubs, and a single huge result is cut on arrival.
   On a long job the developer profile also loads `lean-context`, which does the same inside Pi for what the model
   itself wrote (file contents, inline scripts, old thinking), and `phase-effort`, which lowers thinking once a plan
   exists ([long-builds.md](long-builds.md)).
5. **Every task is a fresh process.** In `plan`/`go`, a worker starts with a brief written to a file (objective,
   inputs, boundaries, checks) and nothing else; results come back as files with a one-line status.
6. **Done means checked.** The runner, not the worker, runs the agreed checks. A worker that says "done" while the
   checks fail is logged as a false claim, retried once with the failure, then split or marked blocked.

## How a request finds its expert

Measured by `bench/agents/routing.py` on 92 requests typed the way people type (10 experts, 12 requests that should
go to nobody):

| Method | Right | Sent to the wrong expert |
|---|---|---|
| Keyword rules alone | 70 of 92 | 5 |
| Decision model (Laya) reading all route lines, then rules | 49 of 92 | 36 |
| Closest example by embedding | 72 of 92 | 6 |
| **Shortlist: closest three by embedding, then Laya among them, then rules** | **87 of 92** | **1** |

The shortlist is what `pi-team route` uses. Going from six experts to eight, Laya reading every route line got worse
(7 wrong experts, then 15, then 36 with ten) while the shortlist held (55 of 60, 70 of 76, 87 of 92). A short list
of conversational phrases is embedded beside the experts' examples, so "thanks" or "tell me a joke" goes to no expert. The embedding step does not get slower as the library grows (0.1 s per request, on the processor, so the chat model stays
loaded). Laya can only read about twenty options, so choosing among three keeps it inside its limit at any library
size. These numbers are from a small set whose test half informed a few wording changes; they will be re-measured
when the next experts land. Without the embedding model, routing falls back to Laya plus rules.

Each profile supplies its own routing data in its header: `route` (one line, 3 to 12 words), `examples` (four
requests in a user's words) and `keywords` (patterns).

## Admission: candidate, then measured

Every profile starts with `status: candidate`. It becomes `measured` only when its task set has been run against the
plain model (same tasks, same model, runs minutes apart, tune tasks for adjusting and held-back test tasks for the
number) and it is not worse. A profile that loses is cut back or removed; more text is not assumed to help.
`pi-team lint` enforces the format: word limits, at most three skills, no role-play wording, standard-library
scripts, a task set that exists.

Every task set must pass `bench/agents/selftest.py` without a model: the untouched folder fails each check and a
reference solution passes it.

## With the internet off

Already offline: the chat model, Laya, the embedding model, every script and every check. The researcher's tools read
from a local collection when `team/research.json` names one (`{"corpus": "FILE"}`); its benchmark runs that way.
What is not installed yet is the reference material itself (an offline encyclopedia, documentation sets, manuals).
Those are large downloads and are the owner's decision.

## The catalogue

| Field | Experts | State |
|---|---|---|
| Computing | developer, security, data-scientist | built, being measured |
| Computing | cryptography, database | built, benchmark queued |
| Computing | sysadmin | briefed, not written |
| Knowledge work | researcher, project-manager | built, being measured |
| Business | finance | built, being measured |
| Business | accountant | briefed, not written |
| Science | mathematician | built, benchmark queued |
| Engineering | electronics | built, benchmark queued |

Proposed next, in the order in which a check can be automated today:

1. **Science and engineering with exact answers:** physics (units and dimensional checks), statistics, chemistry
   (stoichiometry, solutions), mechanics and structures, control and signals, radio (link budgets, antennas),
   embedded firmware.
2. **Computing:** networking, web front end (the page checker already exists), DevOps and containers, technical
   writing of documentation.
3. **Offline resilience:** off-grid power (solar, battery and wire sizing), water (treatment doses, flow), food
   (preservation times, scaling, nutrition arithmetic), repair and maintenance (fault trees), navigation (bearings,
   distances), first aid (protocol look-up only, from an installed reference, with a plain statement that it is not
   a clinician).
4. **Judgement-heavy fields:** law, medicine, tax, translation, teaching. These need reference collections to quote
   from and cannot be scored by a script alone, so they come last and will carry the plainest limits.

## Adding an expert

1. Copy `client/agent/team/agents/_template.md`, fill in the header and at most 350 words of procedure.
2. Write up to three skills and their scripts under `client/agent/team/skills/NAME/`.
3. Write `bench/agents/suites/NAME.py` (six tasks; see `bench/agents/common.py`) and run
   `python3 bench/agents/selftest.py NAME`.
4. Add a note under `docs/research/experts/NAME.md`: what is known about how models get the field wrong, and which
   part of the profile answers which finding.
5. `pi-team lint NAME`, add a few requests to `bench/agents/routing.py`, then run the paired benchmark:
   `python3 bench/agents/run.py --out DIR --suites NAME`.
