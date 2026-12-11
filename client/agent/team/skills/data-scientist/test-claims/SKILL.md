---
name: test-claims
description: Test whether differences or effects in data are real, with a ledger of every test and a correction for multiple comparisons. Use before reporting any "A is better than B", "segment X responds" or "there is an effect" result.
---

# Test claims honestly

1. Write the question as a comparison: which outcome, between which groups, on which unit (user, order, day). Say whether it was asked in advance or found while looking.
2. For each group print n, the rate or mean, and the spread. Tiny groups cannot show anything.
3. Compute a p-value in code:
   - two rates: two-proportion z-test (`scripts/ledger.py ztest x1 n1 x2 n2`);
   - two means: permutation test, 5,000 shuffles, fixed seed (`scripts/ledger.py perm fileA fileB`, one number per line);
   - before/after on the same units: test the per-unit differences against zero.
4. **Record every test you run**, including the dull ones: `python3 scripts/ledger.py add "segment north: B vs A conversion" 0.031`. Looking at 12 segments is 12 tests.
5. Before claiming anything run `python3 scripts/ledger.py report`. It applies the Benjamini-Hochberg correction across all recorded tests and lists which survive at 5%. Only those may be called real. With 10 or more tests and a single p just under 0.05, expect it not to survive.
6. Check the direction inside subgroups before trusting a pooled comparison: if the groups differ in size or mix (region, severity, plan), compare within each subgroup and combine those; a pooled result that flips inside every subgroup is an artefact of the mix.
7. Report effect size with the p-value: the difference in rates or means and a rough interval, not only "significant".
8. Say plainly when nothing survives: "no segment shows a real effect" is a complete answer. Do not pick the best-looking group as the winner.
