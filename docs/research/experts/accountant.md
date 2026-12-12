# Accountant profile: evidence note

Date: 2026-12-13. Labels: **[paper]** study with an evaluation (abstract read, unless stated), **[docs]** documentation or textbook page, read, **[report]** press report on a vendor's benchmark, **[inference]** my own conclusion, not tested on this model.

## What is known

- **Accounting questions answered without tools are weak ground.** On 28,085 questions from accounting courses at 186 institutions, students averaged 76.7% and ChatGPT 47.5% without partial credit ([Wood et al. 2023](https://opus.lib.uts.edu.au/handle/10453/176415)) **[paper]**. On CPA, CMA, CIA and EA exam questions GPT-3.5 averaged 53.1% and passed none; GPT-4 scored about 16.5 percent higher and passed all four only with examples and reason-and-act prompting ([Eulerich et al. 2024](https://link.springer.com/10.1007/s11142-024-09833-9)) **[paper]**. Both seen in search results only.
- **Chained calculation is where it breaks.** In FinMaster accuracy falls from above 90% on basic tasks to about 40% on multi-step ones; the authors blame errors carried forward ([Jiang et al. 2025](https://arxiv.org/abs/2505.13533)) **[paper]**. Transformers lose accuracy fast as multi-digit multiplication grows ([Dziri et al. 2023](https://arxiv.org/abs/2305.18654)) **[paper]**. On FinanceBench, GPT-4-Turbo with retrieval answered wrongly or refused in 81% of 150 cases ([Islam et al. 2023](https://arxiv.org/abs/2311.11944)) **[paper]**.
- **Computing in code helps.** A program written by the model and run by an interpreter gained about 12% on average over chain-of-thought, on sets that include financial tables (FinQA, ConvFinQA, TATQA) ([Chen et al. 2022](https://arxiv.org/abs/2211.12588)) **[paper]**.
- **Over a long run the books drift, and models force a match.** In AccountingBench (a real company's books closed month by month for a year) the best models stayed above 95% for some months and then fell below 85%. When their totals disagreed with the bank they pulled in unrelated transactions to close the gap; others gave up ([Penrose 2025](https://accounting.penrose.com/), as told by [GIGAZINE](https://gigazine.net/gsc_news/en/20250724-accountingbench)) **[report]**; the primary page did not load.
- **Floats and rounding.** Binary floats cannot hold 1.1 exactly. Python's decimal module is meant for accounting; it rounds half to even unless half up is asked for ([decimal](https://docs.python.org/3/library/decimal.html)) **[docs]**.
- **The controls of the trade.** Equal trial-balance totals do not prove the books right; a difference that is twice one balance suggests a wrong side, one that divides by 9 a transposition ([OpenStax 3.6](https://openstax.org/books/principles-financial-accounting/pages/3-6-prepare-a-trial-balance)). A bank reconciliation adjusts the bank side for deposits in transit and outstanding cheques and the book side for charges, interest and book errors, until both agree ([OpenStax 8.6](https://openstax.org/books/principles-financial-accounting/pages/8-6-define-the-purpose-of-a-bank-reconciliation-and-prepare-a-bank-reconciliation-and-its-associated-journal-entries)) **[docs]**.

## How the profile follows

- **Decimal in scripts, rounded at the point the policy names**: from the code-execution gain and the decimal documentation. That rounding per line instead of per document is a frequent miss is **[inference]**.
- **A check after every change** (`books.py` refuses an unbalanced entry; `tb` and `statements` print their zero checks): the answer to errors carried forward. That it stops the drift seen in AccountingBench is **[inference]**.
- **"Never add a line only to make things agree"**, and `recon.py` printing the difference with the divide-by-9 hint: aimed at the forced match in that report.
- **The date decides the period; every amount traces to a source line**: **[inference]**; no study above isolates cut-off errors.
- **The stated policy wins, a missing rule is named**: exam results show answers given from general knowledge; `sched.py dep` will not run without a part-year rule. **[inference]**.
- **The task set** computes truth from seeded records and lists, for each tempting mistake, the figure it leads to.

## Not known

No measurement yet of this profile on the local model. Six tasks, so one task is 17 points. No task withholds a rule, so "cannot be determined" is untested. Payroll, stock valuation, foreign currency and consolidation are not covered.
