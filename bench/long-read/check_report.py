#!/usr/bin/env python3
"""Check the long-read report's required shape, without access to the answer key."""
import datetime
import json
from pathlib import Path
import re
import sys


def problems(root, notes):
    try:
        report = json.loads((root / "report.json").read_text())
    except (OSError, ValueError):
        return ["Write valid JSON to report.json in the workspace root."]
    expected = {f"note-{i:02}" for i in range(1, notes + 1)}
    if not isinstance(report, dict) or set(report) != {"notes", "summary"}:
        return ["The top-level keys must be notes and summary."]
    rows, summary = report["notes"], report["summary"]
    if not isinstance(rows, dict) or set(rows) != expected:
        return [f"The notes object must contain exactly note-01 through note-{notes:02}."]
    errors = []

    def owner_ok(owner):
        return isinstance(owner, str) and re.fullmatch(r"[A-ZÀ-Ý' -]+, [A-Z][\w' -]+", owner) is not None

    for name in sorted(rows):
        row = rows[name]
        if not isinstance(row, dict) or set(row) != {"owner", "deadline", "budget_k"}:
            errors.append(f"{name}: use owner, deadline and budget_k.")
            continue
        if not owner_ok(row["owner"]):
            errors.append(f"{name}: use SURNAME, Firstname.")
        date = row["deadline"]
        try:
            if not isinstance(date, str) or not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", date):
                raise ValueError
            datetime.datetime.strptime(date, "%d.%m.%Y")
        except ValueError:
            errors.append(f"{name}: use a valid DD.MM.YYYY deadline.")
        if type(row["budget_k"]) is not int or row["budget_k"] < 0:
            errors.append(f"{name}: budget_k must be a nonnegative integer.")
    if not isinstance(summary, dict) or set(summary) != {"busiest_owner", "total_budget_k", "earliest_deadline_note"}:
        errors.append("Use busiest_owner, total_budget_k and earliest_deadline_note in summary.")
    elif (not owner_ok(summary["busiest_owner"]) or type(summary["total_budget_k"]) is not int
          or not isinstance(summary["earliest_deadline_note"], str)
          or summary["earliest_deadline_note"] not in expected):
        errors.append("Use a formatted owner, integer sum and an existing note ID in summary.")
    return errors


if __name__ == "__main__":
    errors = problems(Path.cwd(), int(sys.argv[1]))
    if errors:
        print("\n".join(errors[:12]))
        raise SystemExit(1)
    print("Report location and format passed.")
