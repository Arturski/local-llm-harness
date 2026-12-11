---
name: intake
description: Write down a new goal as goal, deliverables, constraints and open questions before any planning. Use first, when a goal arrives.
---

# Intake

Look at the folder (file list, README, any specification). Then write `.team/intake.json`:

```json
{
  "goal": "one sentence: what must be true when this is finished",
  "deliverables": ["each file, program or document that must exist at the end"],
  "constraints": ["languages, tools, things that must not change, limits stated in the request"],
  "unknowns": [
    {"question": "a question whose answer changes what gets built",
     "why": "what would differ",
     "default": "what you will assume if nobody answers"}
  ]
}
```

Rules for unknowns:
- List only questions whose answer changes the result: an ambiguous term, a missing format, two readings of the goal, a missing input file, who or what the result is for.
- At most five. Most goals have one to three. Zero is right only when the request and the files settle everything.
- Every question has a sensible default, so work can continue if nobody answers.
- Do not ask about things you can find out by reading the files.

Write the file and stop. Do not plan and do not start the work.
