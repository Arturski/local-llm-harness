# Mathematician: evidence note

Date: 2026-12-11. Scope: the `mathematician` profile, its skills and task set. For every paper below the arXiv
abstract page was opened; the numbers are the authors' own. Statements marked *inference* are mine. Nothing here has
been measured on the local model yet.

## What is known

- **Models plan better than they calculate.** Chain-of-thought often decomposes a problem correctly and then slips
  in the arithmetic. Having Python run a program the model wrote beat a far larger chain-of-thought model by
  15 points on GSM8K ([Gao et al. 2022, PAL](https://arxiv.org/abs/2211.10435)); Program of Thoughts reports about
  12% average gain over chain-of-thought on five maths and three financial datasets
  ([Chen et al. 2022](https://arxiv.org/abs/2211.12588)). On multi-digit multiplication, transformers appear to match
  patterns, not run a procedure, and accuracy falls fast with size
  ([Dziri et al. 2023](https://arxiv.org/abs/2305.18654)).
- **Answers follow the surface of the problem.** Changing only the numbers of grade-school problems lowers accuracy,
  and one irrelevant clause lowers it by up to 65% ([Mirzadeh et al. 2024, GSM-Symbolic](https://arxiv.org/abs/2410.05229)).
  Reasoning over explicit probability distributions is sensitive to notation and degrades by over 60% as the context
  grows ([Pournemat et al. 2025](https://arxiv.org/abs/2509.10739)).
- **Re-reading an answer does not repair it; running a check does.** Self-correction without outside feedback
  mostly fails and sometimes makes answers worse ([Huang et al. 2023](https://arxiv.org/abs/2310.01798)). Checking
  the answer with code and revising when the check fails raised GPT-4 Code Interpreter from 53.9% to 84.3% on MATH
  ([Zhou et al. 2023](https://arxiv.org/abs/2308.07921)).
- **Agreement between different solution paths signals correctness.** Sampling several reasoning paths and keeping
  the answer they agree on added 17.9 points on GSM8K ([Wang et al. 2022, self-consistency](https://arxiv.org/abs/2203.11171)).
- **Tools help open models as well.** Tool-integrated agents gained 13 to 19 points on ten maths datasets, a 7B model
  reaching 44.6% on MATH ([Gou et al. 2023, ToRA](https://arxiv.org/abs/2309.17452)); a 7B model tuned for a code
  interpreter also improved ([Liao et al. 2024, MARIO](https://arxiv.org/abs/2401.08190)). Both were fine-tuned; the
  gain from instructions alone is not established.
- **Counterexamples are a weak spot.** On a university-level benchmark that asks for a counterexample, even strong
  reasoning models did poorly ([Li et al. 2025, CounterMATH](https://arxiv.org/abs/2502.10454)).

## How the profile follows

| Element of the profile | Basis |
|---|---|
| Every number from code; integers and `Fraction` | PAL, Program of Thoughts, Dziri et al. Exact rationals instead of floats is *inference*: the papers measure execution, not exactness. Task `system` makes floats fail by 1 to 9%. |
| Restate each quantity, domain and boundary first | GSM-Symbolic. *Inference*: writing the conditions out makes the model read this problem, not the one it remembers. |
| A second, independent method (enumeration, smaller cases, simulation with a 3-sigma band, `agree.py`) | Huang et al. (the check must come from outside the model), Zhou et al. (verification by code), Wang et al. (agreement). The table of checks is my design. |
| Counterexample search before any proof (`search.py`), with minimum bounds | CounterMATH. *Inference*: a mechanical search replaces the recall the models lack; the bounds are my choice. |
| "Not determined" when methods disagree | Zhou et al. use the verification result as a confidence signal. Refusing to pick a side is *inference*. |
| `mtools.py` | ToRA relies on symbolic libraries; the sandbox has no sympy, so a small exact toolkit stands in (*inference*). |
| Tasks with fresh numbers and a tempting shortcut | GSM-Symbolic: remembered answers must not help. |

## Open question

Whether a 35B model follows a two-script procedure within 60 turns is unknown until
`bench/agents/run.py --suites mathematician` is run.
