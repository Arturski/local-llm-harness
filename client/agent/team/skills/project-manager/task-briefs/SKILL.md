---
name: task-briefs
description: Format and rules for writing a task list in which every task is a complete brief with runnable checks. Use when writing .team/plan-draft.json or splitting a failed task.
---

# Task list with briefs

Write a JSON list (to the file you were told). One object per task:

```json
[
  {
    "id": "T1",
    "title": "short imperative phrase",
    "profile": "which specialist does it (use the names you were given)",
    "depends": [],
    "objective": "what must be true when the task is done, in one or two sentences",
    "inputs": "exact paths of the files to read, and facts the worker needs that are not in those files",
    "boundaries": "what must not be changed or done",
    "deliver": "exact paths of the files to create or change",
    "checks": ["a shell command that exits 0 only when the task is really done"],
    "budget": 40,
    "approval": false
  }
]
```

Rules:
- Two to five tasks for most goals; never more than eight. One task is fine.
- Order by dependency. `depends` lists the ids whose results this task needs.
- A worker sees only its own brief and the files. Put everything it needs in `objective` and `inputs`.
- `checks` are run by a program in a clean sandbox with no network. Good checks: the project's test command; a script run with a known input whose output is compared (`test "$(python3 tool.py 2 3)" = "5"`); `python3 -m json.tool out.json`; `grep -q` for a required line. A check must fail now, before the work is done. `test -f file` alone is too weak; add a check of the content.
- The last task's checks must show that the whole goal is met, not only its own step.
- Set `approval` to true for steps that delete data, publish, send, spend money or change anything outside this folder.
- No task for "planning", "review" or "summary" unless a file must come out of it.
