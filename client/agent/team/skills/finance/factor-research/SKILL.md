---
name: factor-research
description: Rules for researching a trading signal or factor with a backtest that can be trusted, with a count of every trial. Use when asked to test, backtest or design a factor, signal or strategy. Produces a research note, never a trade.
---

# Factor research that does not fool you

1. Write the hypothesis first, with an economic reason someone could disagree with, in `factor_log.md`. One to three simple factors per round.
2. Fix the dates before looking at results: a training window, a validation window, and a final test window that is touched once. If possible the test window lies after the model's own knowledge cutoff.
3. No look-ahead: a signal computed from day t data trades at t+1 or later. Use only data that existed on that date (no restated fundamentals, no index membership from the future, no delisted companies removed).
4. Costs: include transaction costs and turnover in every backtest. A gross-only result is not a result.
5. Record every trial in `factor_log.md`, including the failures: the expression, parameters, window, and information coefficient, net annual return, volatility and maximum drawdown. Count them.
6. Acceptance is strict because many trials were run: require a t-statistic above 3 on the validation window (not 2), a similar sign in both halves of that window, and a result that survives doubling the cost assumption. With N trials, expect the best of them to look good by chance.
7. Stop after 10 failed debugging attempts on one factor or 15 rounds in all.
8. Evaluate on the test window once, for accepted factors only, and report the drop from validation to test.
9. Output a research note: hypothesis, data, trials run (the count), what survived, the limits. It ends with "This is research, not a recommendation; any order needs a person's decision."

Do not tune on the test window, do not report the best of many variants without the count, and do not turn a result into buy or sell instructions.
