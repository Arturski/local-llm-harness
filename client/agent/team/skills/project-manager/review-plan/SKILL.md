---
name: review-plan
description: Checklist for criticising and repairing a draft task list before it is shown to the user. Use on .team/plan-draft.json after it was written.
---

# Review a draft task list

Read the goal, the answers to the open questions and the draft. Check each point, fix the draft, and write the corrected JSON list back to the same file.

1. **Coverage.** List every requirement in the goal and the specification files. For each, name the task that delivers it. Add what is missing to an existing task's objective; add a task only if no task fits.
2. **Checks.** For every task: is there at least one check; would it fail right now; does it test behaviour or content, not only that a file exists; can it run with no network and no input from a person? Rewrite weak checks.
3. **Whole goal.** Do the last task's checks prove the goal, including requirements delivered by earlier tasks?
4. **Self-contained briefs.** Could someone who sees only one brief and the files do that task? Replace "the file", "as above", "the function" with exact paths and names.
5. **Order.** Does any task need something a later task produces? Fix `depends`.
6. **Size.** Merge tasks that touch the same file for the same purpose. Split a task that needs two different specialists.
7. **Assumptions.** Where an open question was answered by a default, make sure the task that depends on it says so in `inputs`.

Change only what these points require. Output only the JSON list in the file.
