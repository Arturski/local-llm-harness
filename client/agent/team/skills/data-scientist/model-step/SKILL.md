---
name: model-step
description: Build a predictive model in small measured steps with an honest validation split and an experiment log. Use when asked to predict, forecast, classify or train a model.
---

# Build a model step by step

1. Profile the data first (profile-data skill). Find the target, the identifier and any column that would not be known at prediction time. Compare the columns of the training file with the file to predict: a column that exists only in training, or is computed from the target, is a leak; never use it.
2. Split once: hold out 20-25% of the training rows with a fixed random seed (by group or by time if rows are grouped or dated). This validation part is only for measuring.
3. Baseline first: predict the mean, median or most common value. Print its error. Every later step must beat it.
4. Each step is one script file that trains on the training part only, prints one line `VALIDATION <metric> = <number>`, and changes one thing compared with the best script so far. Simple first: group averages, a one- or two-variable linear fit, a small tree. No tuning or ensembles until a simple model works.
5. After each run append a line to `experiments.md`: script, the one change, the validation number, kept or discarded. Keep a change only if validation improved by more than run-to-run noise.
6. Drop columns that do not help on validation. A column of noise that looks useful on the training part is the usual trap.
7. Stop after five steps without improvement, or at the step budget.
8. Final: retrain the best script on all training rows, write predictions in exactly the requested format (same ids, same order, no missing rows), and read the file back to check the row count.
9. Report the baseline, the final validation number and what the model uses. Do not report training-set scores as performance.
