#!/usr/bin/env python3
"""Verify service restart and resume with disposable state and Bob's existing inference relay."""
import argparse
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import tempfile
import time
import urllib.request


def wait_for(predicate, seconds, description):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        result = predicate()
        if result:
            return result
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {description}")


def run(release, root):
    root = Path(root)
    config = root / "conf"
    data = root / "data"
    config.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    token = secrets.token_urlsafe(24)
    (config / "config.json").write_text(json.dumps({"listen": [f"127.0.0.1:{port}"]}))
    (config / "keys").write_text(f"fixture {token}\n")
    os.environ.update(HARNESS_HOME=str(data), HARNESS_CONF=str(config))
    os.environ.pop("HARNESS_FAKE_TEAM", None)
    loader = importlib.machinery.SourceFileLoader(
        "recovery_api", str(release / "server/harness/harness-api"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    api = importlib.util.module_from_spec(spec)
    loader.exec_module(api)
    # The separately running service owns the existing production sockets and relay.
    api.network = lambda: None
    api.sockets = lambda: None

    def request(method, path, body=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method=method)
        with urllib.request.urlopen(req, timeout=3) as response:
            return response.status, json.load(response)

    def alive():
        try:
            return request("GET", "/health")[1]["ok"]
        except OSError:
            return False

    def start():
        pid = os.fork()
        if pid == 0:
            try:
                api.main()
            finally:
                os._exit(1)
        return pid

    def kill(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.waitpid(pid, 0)

    pid = start()
    jobs = []
    try:
        wait_for(alive, 10, "isolated API")
        task = (
            "This is a restart verification in a disposable project. Inspect whether stage-one.txt exists first. "
            "If absent, create stage-one.txt containing exactly the line stage-one using a separate tool call. "
            "Then call bash with 'sleep 45' in its own tool call before proceeding. "
            "If stage-one.txt already exists, keep it untouched and skip the sleep. "
            "After the applicable steps, write complete to stage-two.txt and answer done."
        )
        _, first = request("POST", "/v1/jobs", {"message": task, "minutes": 3,
                                                "profile": "developer", "model": "qwen4:35b-a3b"})
        jid, chat = first["id"], first["chat_id"]
        jobs.append(jid)
        work = data / "chats" / chat / "work"
        marker = work / "stage-one.txt"

        def checkpoint():
            job = request("GET", f"/v1/jobs/{jid}")[1]
            state = job.get("checkpoint") or {}
            if job["status"] in ("failed", "done"):
                raise RuntimeError(f"Initial job ended before interruption ({job['status']}, {job['error']})")
            return state if marker.is_file() and state.get("turns", 0) >= 1 else None

        partial = wait_for(checkpoint, 90, "first file and checkpoint")
        assert marker.read_text().strip() == "stage-one"
        assert not (work / "stage-two.txt").exists()
        stamp = marker.stat().st_mtime_ns
        kill(pid)
        pid = start()
        wait_for(alive, 10, "isolated API after restart")
        interrupted = request("GET", f"/v1/jobs/{jid}")[1]
        assert interrupted["status"] == "failed" and interrupted["error"]["code"] == "interrupted"
        assert interrupted["checkpoint"]["turns"] >= partial["turns"]
        assert not (work / "stage-two.txt").exists()
        status, resumed = request("POST", f"/v1/jobs/{jid}/resume")
        resumed_id = resumed["id"]
        jobs.append(resumed_id)
        assert status == 202 and resumed["chat_id"] == chat and resumed["resumed_from"] == jid
        status, duplicate = request("POST", f"/v1/jobs/{jid}/resume")
        assert status == 200 and duplicate["id"] == resumed_id

        def finished():
            job = request("GET", f"/v1/jobs/{resumed_id}")[1]
            return job if job["status"] in ("done", "failed", "cancelled") else None

        done = wait_for(finished, 150, "resumed job completion")
        assert done["status"] == "done" and not done["error"], (done["status"], done["error"])
        assert (work / "stage-two.txt").read_text().strip() == "complete"
        assert marker.read_text().strip() == "stage-one" and marker.stat().st_mtime_ns == stamp
        assert done["checkpoint"]["state"] == "attempt_finished"
        print(json.dumps({"release": api.commit(), "interrupted_turns": partial["turns"],
                          "resumed_turns": done["checkpoint"]["turns"], "same_workspace": True,
                          "prior_file_unchanged": True, "duplicate_request_reused_job": True,
                          "completed": True}), flush=True)
    finally:
        kill(pid)
        for job in jobs:
            api.stop_job({"id": job}, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=Path.home() / "harness-service/current")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bob-recovery-") as root:
        run(args.release.resolve(), root)


if __name__ == "__main__":
    main()
