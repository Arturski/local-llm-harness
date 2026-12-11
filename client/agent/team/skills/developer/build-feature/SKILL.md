---
name: build-feature
description: Checklist-and-test procedure for adding or extending behaviour to a written specification or list of requirements. Use when asked to implement, add or extend something.
---

# Build to a specification

1. Write `CHECKLIST.md`: one line per requirement, copied in your own words from the request and from any SPEC, REQUIREMENTS or README file. Include error cases, output formats and exit statuses. Number them.
2. Read the files you will change and follow their existing style.
3. Take one checklist line at a time:
   a. write a test for it (or a command with the expected output);
   b. run it and see it fail because the behaviour is missing, not because of a typo or import error;
   c. write the least code that makes it pass;
   d. run the whole test command; fix anything you broke;
   e. tick the line in `CHECKLIST.md` with the command you ran.
4. If a line fails twice, split that line into smaller steps. Do not rewrite everything.
5. When all lines are ticked, read the specification again from top to bottom and compare each sentence with the code. Add any line you missed and do step 3 for it.
6. Finish by running the whole test command and reporting its output.

Keep the tests you wrote. Do not weaken a test to make it pass.
