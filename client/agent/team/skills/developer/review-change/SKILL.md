---
name: review-change
description: Independent review of a finished change against its requirements, with yes/no criteria and a verdict. Use when asked to review, check or approve code or a diff, not when writing it.
---

# Review a change

You are checking someone else's claim that the work is done. Treat their report as unproven.

1. Read the requirements, then the change (`git diff` if the folder is a repository, otherwise the files named).
2. Run the project's tests and any command the author named as proof. A claim you could not re-run is "not verified".
3. Answer each question with yes or no and a file:line:
   - Files: is every changed file needed for the request, and is nothing needed missing? (weight 2)
   - Requirements: is every written requirement implemented, including error cases and formats? (weight 3)
   - Integrity: were tests left intact, with no expected values edited, no checks skipped, no hard-coded answers? (weight 3)
   - Behaviour: does it run without errors on a normal input and on two edge inputs that you try yourself? (weight 2)
4. List problems only of these kinds: does not run, wrong result, requirement not met, error swallowed, test weakened. Leave out style and anything that was already there.
5. For each problem, open the lines again and confirm it. Drop what you cannot confirm.

Report: `VERDICT: pass | fail | not verified`, the score out of 10, then one line per problem as `file:line - what is wrong - how to fix`. Say "no problems found" if there are none. Do not fix anything yourself.
