---
name: fix-bug
description: Reproduce-first procedure for fixing a bug, a failing test or wrong output. Use when something that exists behaves wrongly.
---

# Fix a bug

1. Read the whole error or report. Find the code with a search, then read only the relevant lines.
2. Reproduce it: write a small script or test that shows the wrong behaviour and run it. Keep the failing output. If you cannot reproduce it in two tries, stop and report what you tried.
3. Write the cause in one sentence before editing: which line does what wrong, and for which input. If the bad value comes from elsewhere, follow it back to where it is created and fix it there.
4. Make the smallest change that removes the cause. One change at a time.
5. Run the reproduction again, then the project's whole test command, not only your new test.
6. Try two inputs near the bug (empty, zero, boundary, unsorted, repeated).
7. If a fix does not work, undo it before trying the next idea. After three failed fixes, stop: list what you tried and what each attempt showed.
8. Before reporting: run the reproduction once more against the final code, turn it into a test or delete it, and check that you changed nothing unrelated.

Warning signs that you are off track: you are editing without having seen the failure; a new test passed the first time it ran (then it does not test the bug); you changed a test's expected value; you are about to try the same command again.
