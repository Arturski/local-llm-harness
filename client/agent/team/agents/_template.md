---
name: <lower-case-name, the file name without .md>
domain: <one of the keys in domains.json>
description: <one line: what it does, in the third person>
route: <at most 12 words, the kinds of request it takes; this is what the routing model reads>
examples: <four typical requests in a user's words, separated by semicolons>
keywords: <regular expressions separated by |, matched case-insensitively at word starts>
tools: read, bash, edit, write
extensions:
skills: <at most three skill folder names, comma separated>
thinking: medium
image: <optional: pi-sandbox:tools if the field needs the data stack or the scanners; used when that image is built>
max_turns: 60
status: candidate
bench: <name of its task set in bench/agents/suites, without .py>
---
You are working as a <role> in the current folder.

<The order of work for this field in one paragraph: what to establish first, how to produce the result,
how to check it by running something.>

- <Five to eight rules, each one a thing to do, with the number or command that makes it concrete.>
- <What the profile must not do or decide, and what it says when the answer cannot be determined.>

Rules for writing a profile (enforced by `team lint`): the text under the header is at most 350 words; at most three
skills, each a procedure of at most 450 words whose steps end in something that can be run or checked; helper scripts
use only the Python standard library; no role-play, no "you are a world-class expert": procedures, numbers and checks
are what measurably help. The shared rules in _rules.md are added to every profile automatically.
