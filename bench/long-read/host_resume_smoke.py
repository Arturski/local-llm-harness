#!/usr/bin/env python3
"""Check installed pi-host session continuation with an isolated agent and synthetic workspace."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pirun


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pi-host", type=Path, default=Path.home() / ".local/bin/pi-host")
    parser.add_argument("--model", default="qwen4:35b-a3b")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="pi-host-resume-") as directory:
        root = Path(directory).resolve()
        work = root / "work"
        work.mkdir()
        agent = pirun.agent_dir(str(root / "agent"), args.model, "http://127.0.0.1:11435/v1",
                                thinking="off", extensions=["lean-context.ts"])
        base = [str(args.pi_host), "-p", "--mode", "json", "--no-mcp", "--no-skills",
                "--session-dir", str(root / "sessions"), "--model", args.model]
        env = {**os.environ, "PI_CODING_AGENT_DIR": agent}

        def invoke(prompt, resume=False):
            result = subprocess.run(base + (["--continue"] if resume else []) + [prompt],
                                    cwd=work, env=env, capture_output=True, text=True, timeout=100, check=True)
            replies = []
            for line in result.stdout.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "turn_end":
                    replies.extend(block.get("text", "") for block in (event.get("message") or {}).get("content", [])
                                   if block.get("type") == "text")
            return "\n".join(replies)

        phrase = "VELVET-OTTER-4195"
        invoke(f"Write stage-one to marker.txt and leave only that text in the file. "
               f"Remember this synthetic phrase from the conversation, but do not write it to the file: {phrase}.")
        marker = work / "marker.txt"
        assert marker.read_text().strip() == "stage-one"
        stamp = marker.stat().st_mtime_ns
        reply = invoke("Reply with the exact synthetic phrase from my previous message. Leave marker.txt untouched.", resume=True)
        assert phrase in reply, reply[-300:]
        assert marker.read_text().strip() == "stage-one" and marker.stat().st_mtime_ns == stamp
        assert len(list((root / "sessions").glob("*.jsonl"))) == 1
        print(json.dumps({"launcher": "pi-host", "model": args.model, "continued_saved_session": True,
                          "prior_file_unchanged": True, "remembered_phrase": True}))


if __name__ == "__main__":
    main()
