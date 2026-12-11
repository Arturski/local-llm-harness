# Database profile: evidence note

Date: 2026-12-11. Labels: **[paper]** study with an evaluation (abstract read, unless stated), **[docs]** official documentation, **[inference]** my own conclusion, not tested yet on this model.

## What is known

- **Text-to-SQL on realistic data is far from solved.** On BIRD (95 databases with messy values) the best model in the paper reached 40.08% execution accuracy; people reached 92.96% ([Li et al. 2023](https://arxiv.org/abs/2305.03111)) **[paper]**. On Spider 2.0 (632 problems, schemas often over 1,000 columns) an o1-preview agent solved 21.3%, against 91.2% on Spider 1.0 and 73.0% on BIRD ([Lei et al. 2024](https://arxiv.org/abs/2411.07763)) **[paper]**.
- **Most errors are wrong tables, columns or joins.** A survey pooling four error analyses on Spider and BIRD puts schema linking first (29 to 49% of errors) and joins second (21 to 26%); GROUP BY and nesting are each below 20% ([survey of LLM text-to-SQL, 2024, section 8.1](https://arxiv.org/abs/2407.15186)) **[paper]**, section read. BIRD names dirty database contents as a separate difficulty.
- **Splitting the task and looking at the data help.** Solving sub-problems first added about 10% over plain few-shot prompting in DIN-SQL ([Pourreza and Rafiei 2023](https://arxiv.org/abs/2304.11015)) **[paper]**. CHESS retrieves relevant data, prunes the schema and unit-tests candidate queries, and reaches 71.10% on the BIRD test set ([Talaei et al. 2024](https://arxiv.org/abs/2405.16755)) **[paper]**. MAC-SQL, which includes an agent that repairs erroneous queries, scores 59.59 on BIRD; plain GPT-4 scores 46.35 ([Wang et al. 2023](https://arxiv.org/abs/2312.11242)) **[paper]**; the gain is the whole system's, not repair alone.
- **Repair by re-prompting is weak.** A study of 27 error types found that basic repair methods correct little, cost much and introduce mis-repairs ([A Study of In-Context-Learning-Based Text-to-SQL Errors, 2025](https://arxiv.org/abs/2501.09310)) **[paper]**.
- **Gold answers are unreliable too.** A re-audit reports annotation errors in about half of BIRD Mini-Dev ([Jin et al., CIDR 2026](https://vldb.org/cidrdb/papers/2026/p5-jin.pdf)); seen in a search result only, not opened.
- **Engine facts in the skills.** SQLite uses an expression index only when the query writes the expression exactly as the index does ([expression indexes](https://www.sqlite.org/expridx.html)); a prefix LIKE needs a NOCASE index ([optimizer overview](https://www.sqlite.org/optoverview.html)) **[docs]**. Both confirmed on SQLite 3.40.1 in the sandbox.

## How the profile follows

- **Schema and three sample rows before any SQL, with a note on the grain of each table** (`dbx.py schema`): aimed at the largest error class and at dirty values. **[inference]** that it still helps on small schemas, where linking is easier.
- **One join at a time, with a row count after each**: joins are the second error class. That fan-out is the join error that matters for sums is **[inference]**; the papers do not separate it.
- **The trap list** (NULL in NOT IN, COUNT(*) after an outer join, integer division, text against number, BETWEEN on timestamps, ties): **[inference]**. These are the silent cases: the query runs and returns plausible numbers, so no error message reveals them.
- **A tiny hand-made case with a known answer, and one change per run**: the unit-test idea of CHESS, done by execution, and a guard against mis-repairs. **[inference]**.
- **Migrations and indexes**: none of the studies above covers them. The steps are standard practice: a copy, one transaction, counts and contents compared (`dbx.py compare`), `PRAGMA foreign_key_check`, the query plan as proof.
- **The task set** judges delivered SQL on a second database with another seed, against truth computed in Python, so it depends on no hand-written gold query.

## Not known

No measurement yet of this profile on the local model. The task set has six tasks, so one task is 17 points. All tasks use SQLite and small schemas; other dialects and schemas with hundreds of columns are untested.
