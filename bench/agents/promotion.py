#!/usr/bin/env python3
"""Compare matched coding benchmark runs before changing the default model."""
import argparse
import json
from pathlib import Path
from statistics import median


def load(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    rows = {}
    for line in (folder / "results.jsonl").read_text().splitlines():
        row = json.loads(line)
        key = tuple(row[k] for k in ("suite", "task", "arm", "run"))
        if key in rows:
            raise ValueError(f"{folder} has duplicate rows for {key}")
        rows[key] = row
    return manifest, rows


def compare(baseline, candidate, minimum):
    bm, before = baseline
    cm, after = candidate
    reasons = []
    for field in ("revision", "image_id"):
        if bm[field] != cm[field]:
            reasons.append(f"{field} differs")
    for option in sorted(set(bm["options"]) | set(cm["options"])):
        if option != "model" and bm["options"].get(option) != cm["options"].get(option):
            reasons.append(f"option {option} differs")
    if set(before) != set(after):
        reasons.append("run sets differ")
    keys = sorted(set(before) & set(after))
    if len(keys) < minimum:
        reasons.append(f"need at least {minimum} matched runs")
    regressions = []
    invalid = []
    ratios = []
    for key in keys:
        left, right = before[key], after[key]
        if any(not row.get("turns") or str(row.get("detail")).startswith(("hidden tests did not run", "check crashed"))
               for row in (left, right)):
            invalid.append(key)
            continue
        if right.get("slept_s", 0) >= 30 or left.get("slept_s", 0) >= 30:
            reasons.append(f"host suspended during {key}")
        if right.get("error") or right.get("tripped") or right.get("stop") in ("error", "length"):
            regressions.append(key)
        elif right["score"] < left["score"] or (left["pass"] and not right["pass"]):
            regressions.append(key)
        if left.get("wall_s") and right.get("wall_s"):
            ratios.append(right["wall_s"] / left["wall_s"])
    ratio = round(median(ratios), 3) if ratios else None
    if regressions:
        reasons.append("candidate regressed or stopped early")
    if invalid:
        reasons.append("some runs did not execute the agent or evaluator")
    if ratio is None or len(ratios) != len(keys):
        reasons.append("matched timings are incomplete")
    improved = sum(after[k]["score"] > before[k]["score"] for k in keys)
    if not improved and (ratio is None or ratio >= 1):
        reasons.append("candidate showed no correctness or median runtime improvement")
    return {"eligible": not reasons, "matched_runs": len(keys), "improved_scores": improved,
            "baseline_digest": bm["model_digest"], "candidate_digest": cm["model_digest"],
            "median_candidate_to_baseline_wall_ratio": ratio, "regressions": regressions,
            "invalid_runs": invalid, "reasons": reasons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--minimum", type=int, default=6)
    args = parser.parse_args()
    if args.minimum < 1:
        parser.error("--minimum must be positive")
    try:
        report = compare(load(args.baseline), load(args.candidate), args.minimum)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return 0 if report["eligible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
