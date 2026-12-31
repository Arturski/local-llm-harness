#!/usr/bin/env python3
"""Exercise the installed sandbox runner with a protected acceptance check."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import pirun
from suites.dev import PAGE_PROMPT, PAGE_TESTS, page_setup


def report_fixture(work, evidence):
    source = REPO / "bench/long-read"
    spec = importlib.util.spec_from_file_location("long_read_fixture", source / "task.py")
    task = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(task)
    prompt, key = task.make(work, 8, 1)
    checker = evidence / "check_report.py"
    shutil.copy2(source / "check_report.py", checker)
    return prompt, checker, ["8"], task, key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory for the fixture and its evidence")
    parser.add_argument("--model", default="qwen4:35b-a3b")
    parser.add_argument("--runner", type=Path, default=Path.home() / ".local/bin/pi-team")
    parser.add_argument("--expect-overflow", action="store_true", help="require one rejected attempt and an actionable diagnosis")
    parser.add_argument("--task", choices=("coding", "report"), default="coding")
    parser.add_argument("--pressure-lines", type=int, default=0,
                        help="include benign background text before the task to exercise long prompts")
    args = parser.parse_args()
    if not 0 <= args.pressure_lines <= 7000:
        parser.error("--pressure-lines must be between 0 and 7000")
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    work = output / "work"
    work.mkdir()
    agent = output / "agent"
    pirun.agent_dir(str(agent), args.model, "http://host.docker.internal:11435/v1")
    shutil.copytree(REPO / "client/agent/team", agent / "team")
    shutil.copytree(REPO / "client/agent/extensions", agent / "team/extensions")
    evidence = work / ".team/evidence"
    evidence.mkdir(parents=True)
    task = key = None
    arguments = []
    if args.task == "report":
        prompt, checker, arguments, task, key = report_fixture(work, evidence)
    else:
        page_setup(work)
        prompt = PAGE_PROMPT
        checker = evidence / "check_paging.py"
        checker.write_text(PAGE_TESTS + "\nif __name__ == '__main__':\n    unittest.main()\n")
    original_checker = checker.read_bytes()
    check = "PYTHONPATH=. python3 " + " ".join([str(checker.relative_to(work)), *arguments])
    before = subprocess.run([sys.executable, str(checker), *arguments], cwd=work, capture_output=True,
                            text=True, env={**os.environ, "PYTHONPATH": str(work), "PYTHONDONTWRITEBYTECODE": "1"})
    if before.returncode != 1 or (args.task == "coding" and "Ran 8 tests" not in before.stderr):
        raise RuntimeError("The acceptance check did not reject the starter fixture as expected.")
    (output / "before.txt").write_text(before.stdout + before.stderr)
    env = {**os.environ, "PI_SANDBOX_AGENT_DIR": str(agent)}
    prompt += "\nWhen the acceptance command passes, report the result and finish."
    if args.pressure_lines:
        prompt = ("The following repeated lines are synthetic background for measuring context use. "
                  "The actual coding task follows them.\n\n"
                  + "Synthetic placeholder line.\n" * args.pressure_lines
                  + "\n" + prompt)
    result = subprocess.run([str(args.runner.resolve()), "do", "--profile", "developer", "--check", check, "--json", prompt],
                            cwd=work, env=env, capture_output=True, text=True)
    (output / "runner-stdout.txt").write_text(result.stdout)
    (output / "runner-stderr.txt").write_text(result.stderr)
    if args.expect_overflow:
        state = json.loads((work / ".team/tasks.json").read_text())["tasks"][0]
        assert result.returncode == 1 and (state["status"], state["attempts"], state["last_stop"]) == ("blocked", 1, "context"), state
        assert "Move bulky input into workspace files" in state["summary"]
        report = {"model": args.model, "pressure_lines": args.pressure_lines, "attempts": 1,
                  "provider_limit_detected": True, "diagnosis": state["summary"]}
        (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))
        return
    if result.returncode:
        raise SystemExit(f"pi-team exited {result.returncode}. See {output / 'runner-stdout.txt'} and the workspace evidence.")
    tasks = json.loads(result.stdout.splitlines()[-1])["tasks"]
    assert tasks[0]["status"] == "done" and tasks[0]["verified"] == "agreed checks", tasks
    assert checker.read_bytes() == original_checker
    attempt = tasks[0]["attempts"]
    check_log = (evidence / f"T1-{attempt}.txt").read_text()
    expected = "Ran 8 tests" if args.task == "coding" else "Report location and format passed."
    assert "exit status 0" in check_log and expected in check_log, check_log
    with (work / ".team/progress.jsonl").open() as progress:
        reports = [event for event in map(json.loads, progress)
                   if event.get("event") == "report" and event.get("attempt") == attempt]
    assert reports, "No agent completion event was recorded"
    peak_prompt = 0
    compactions = 0
    for path in (work / ".team/sessions").glob("T1-*.jsonl"):
        for line in path.read_text().splitlines():
            event = json.loads(line)
            if event.get("type") == "turn_end":
                usage = (event.get("message") or {}).get("usage") or {}
                peak_prompt = max(peak_prompt, (usage.get("input") or 0) + (usage.get("cacheRead") or 0))
            if event.get("type") == "compaction_end" and event.get("result"):
                compactions += 1
    report = {"model": args.model, "task": args.task, "attempts": attempt, "starter_failed": True,
              "pressure_lines": args.pressure_lines, "peak_prompt_tokens": peak_prompt, "compactions": compactions,
              "agent_stop": reports[-1].get("tripped"), "agent_claim": reports[-1].get("claim"),
              "verified": tasks[0]["verified"], "evidence": str(evidence / f"T1-{attempt}.txt")}
    if task:
        score = task.score(work, key)
        report["report_score"] = score
    else:
        report["checks_passed"] = 8
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    if task and report["report_score"]["facts"] != 1:
        raise SystemExit("The format check passed, but independent factual grading found errors.")


if __name__ == "__main__":
    main()
