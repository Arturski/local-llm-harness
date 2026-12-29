#!/usr/bin/env python3
"""Run the same local coding tasks for two models and leave a promotion report."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", default="qwen3.6:35b")
    parser.add_argument("--candidate", default="qwen4:35b-a3b")
    parser.add_argument("--tasks", default="paginate,inventory,durations")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=100)
    parser.add_argument("--max-turns", type=int, default=16)
    parser.add_argument("--metadata-url", default="http://127.0.0.1:11435")
    parser.add_argument("--base-url", default="http://host.docker.internal:11435/v1")
    parser.add_argument("--report-only", action="store_true", help="evaluate existing baseline and candidate folders")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    here = Path(__file__).resolve().parent
    destination = args.out.resolve()
    if ":" in str(destination):
        parser.error("--out must avoid colons for Docker mounts")
    folders = [destination / name for name in ("baseline", "candidate")]
    if not args.report_only:
        for folder, model in zip(folders, (args.baseline, args.candidate)):
            command = [sys.executable, str(here / "run.py"), "--out", str(folder),
                       "--model", model, "--suites", "dev", "--tasks", args.tasks, "--arms", "base",
                       "--runs", str(args.runs), "--timeout", str(args.timeout),
                       "--max-turns", str(args.max_turns), "--metadata-url", args.metadata_url,
                       "--base-url", args.base_url]
            subprocess.run(command, check=True)
    report = subprocess.run([sys.executable, str(here / "promotion.py"), *(str(p) for p in folders)],
                            capture_output=True, text=True)
    if report.returncode not in (0, 1):
        print(report.stderr.strip(), file=sys.stderr)
        return report.returncode
    temporary = destination / (".promotion-" + str(os.getpid()))
    temporary.write_text(report.stdout, encoding="utf-8")
    temporary.replace(destination / "promotion.json")
    print(report.stdout, end="")
    return report.returncode


if __name__ == "__main__":
    raise SystemExit(main())
