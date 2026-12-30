#!/usr/bin/env python3
"""Replay an identical one-token request through two isolated proxies and real Ollama."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pirun


def run_case(label, config, body, port, upstream):
    proxy, home = pirun.local_proxy(config, port, upstream)
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
        path = Path(home) / "logs/ctx-proxy.log"
        deadline = time.monotonic() + 3
        while not path.exists() or not path.stat().st_size:
            if time.monotonic() > deadline:
                raise RuntimeError("Proxy did not record the synthetic request")
            time.sleep(0.1)
        entry = json.loads(path.read_text().splitlines()[-1])
        choice = result["choices"][0]
        return {"policy": label, "finish_reason": choice["finish_reason"],
                "completion_tokens": result["usage"]["completion_tokens"],
                "answer": choice["message"].get("content"), "capped": entry["capped"],
                "reply_limit": entry.get("reply_limit")}
    finally:
        proxy.terminate()
        proxy.wait(timeout=10)
        shutil.rmtree(home)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen4:35b-a3b")
    parser.add_argument("--port", type=int, default=11463)
    parser.add_argument("--upstream-port", type=int, default=11462)
    a = parser.parse_args()
    tool_call = {"id": "call_fixture", "type": "function",
                 "function": {"name": "read_fixture", "arguments": "{}"}}
    body = {"model": a.model, "max_tokens": 1, "temperature": 0, "stream": False, "messages": [
        {"role": "user", "content": "Read the fixture, then reply with exactly the pass code on its first line."},
        {"role": "assistant", "content": "", "tool_calls": [tool_call]},
        {"role": "tool", "tool_call_id": "call_fixture",
         "content": "Pass code: BLUE RIVER 1927\n" + "Synthetic placeholder line.\n" * 1400},
    ]}
    settings = {"high_chars": 36000, "low_chars": 12000, "keep": 4, "reply_cap": 8192}
    upstream = f"127.0.0.1:{a.upstream_port}"
    tunnel = pirun.ollama_tunnel(a.upstream_port)
    try:
        before = run_case("previous", settings, body, a.port, upstream)
        after = run_case("recovery", {**settings, "context_tokens": 32768}, body, a.port, upstream)
        print(json.dumps({"model": a.model, "control": before, "recovery": after}, indent=2))
        assert before["capped"] and before["finish_reason"] == "length" and before["completion_tokens"] == 1
        assert after["capped"] and after["reply_limit"] == [1, 8192]
        assert after["finish_reason"] == "stop" and "BLUE RIVER 1927" in (after["answer"] or "")
    finally:
        if tunnel:
            tunnel.terminate()
            tunnel.wait(timeout=10)


if __name__ == "__main__":
    main()
