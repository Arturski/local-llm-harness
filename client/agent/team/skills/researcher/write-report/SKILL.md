---
name: write-report
description: Write a report section by section from saved findings and verify every citation. Use after evidence has been gathered and a written report or summary is wanted.
---

# Write and verify a report

1. Run `python3 $TEAM/bin/research state` and work only from that list, not from what you remember of the pages.
2. Write an outline: one heading per sub-question of the brief, and under each the finding ids that belong there. A heading with no findings is either dropped or goes back to the gather-evidence skill for one more round.
3. Write one section at a time. Before each section, re-read the quotes of its findings. Every sentence that states a fact, number, date or name ends with its finding id, like [E4]. Sentences that are your own conclusion say so ("This suggests ...").
4. Keep numbers exactly as quoted, with their unit and year.
5. Where sources disagree, say so and say which you follow and why.
6. End with "What is not established": open sub-questions and weak spots.
7. End with a source list: one line per page used, with its finding ids.
8. Verify: `python3 $TEAM/bin/research check --report report.md --min-sources 3`. Fix every problem it prints and run it again until it passes. Do not change a finding's quote to fit the text; change the text to fit the quote.
