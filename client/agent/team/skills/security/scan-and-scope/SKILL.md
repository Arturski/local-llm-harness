---
name: scan-and-scope
description: Write a short threat model for a codebase and produce a list of candidate findings with a scanner. Use when asked to audit or review code and no list of findings exists yet.
---

# Scope, then scan

1. If `threat-model.md` does not exist, write it (under 40 lines) from the code and README:
   - **What it is** and who uses it.
   - **Entry points**: every place outside data comes in (HTTP parameters, files, command-line arguments, environment, database rows written by others).
   - **Assets**: what must not leak or change (passwords, tokens, other users' data, files outside the data folder, the ability to run commands).
   - **Trusted**: what the attacker cannot control (the operator's configuration, files shipped with the program).
   - **In scope**: the bug classes that matter for this program.
   Mark anything you had to guess with "(assumed)" so a person can correct it.
2. Run the scanner: `python3 scripts/quickscan.py . > findings.json`. It uses semgrep, bandit and gitleaks when they are installed and a built-in pattern list otherwise. It prints how many files it covered; zero files or zero findings on real code means the scan did not work, not that the code is clean.
3. Do not delete findings. Order them: those on a path from an entry point to an asset first.
4. Hand each finding to the verify-finding skill, one at a time.

A scanner finds candidates. Most are false; none is proven until verified.
