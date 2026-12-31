#!/usr/bin/env python3
"""Regression checks for promotion and rollback state in harness-update."""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("harness_update", os.path.join(HERE, "harness-update"))
spec = importlib.util.spec_from_loader(loader.name, loader)
update = importlib.util.module_from_spec(spec); loader.exec_module(update)


class RollbackState(unittest.TestCase):
    def test_unconfirmed_release_can_roll_back_after_startup_failure(self):
        state = {"previous": "/releases/old", "switched": "2026-12-27T09:34:06Z"}
        self.assertTrue(update.rollback_candidate("/releases/new", state, None))

    def test_live_release_confirmation_clears_rollback_window(self):
        state = {"previous": "/releases/old", "switched": "2026-12-27T09:34:06Z"}
        fields = update.confirmation("0123456789abcdef", state, "0123456789ab")
        self.assertIsNotNone(fields)
        state.update(fields)
        self.assertIsNone(state["previous"])
        self.assertIsNone(state["switched"])
        self.assertFalse(update.rollback_candidate("/releases/0123456789ab", state, None))

    def test_old_health_does_not_confirm_new_release(self):
        state = {"previous": "/releases/old", "switched": "2026-12-27T09:34:06Z"}
        self.assertIsNone(update.confirmation("0123456789abcdef", state, "old-release"))
        self.assertTrue(update.rollback_candidate("/releases/0123456789ab", state, None))

    def test_release_verifier_records_proxy_checks_and_smoke(self):
        project = os.path.abspath(os.path.join(HERE, "../.."))
        with patch.object(update, "sh", return_value="sandbox smoke fixture") as commands, patch.object(update, "build"):
            result = update.verify(project, real=True, check_proxy=True)
        paths = [os.path.basename(call.args[1]) for call in commands.call_args_list]
        self.assertIn("test_ctx_proxy.py", paths)
        self.assertIn("test_harness_api.py", paths)
        self.assertEqual(result["proxy_tests"], "passed")
        self.assertEqual(result["sandbox_smoke"], "sandbox smoke fixture")

    def test_oversize_prompt_stops_without_retrying_or_splitting(self):
        project = Path(HERE).parents[1]
        with tempfile.TemporaryDirectory() as work:
            fixture = Path(work) / "fake-pi"
            message = {"role": "assistant", "content": [], "stopReason": "error",
                       "errorMessage": "400: the prompt is longer than the context length currently available"}
            event = json.dumps({"type": "turn_end", "message": message})
            fixture.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdin.read()\nprint(" + repr(event) + ", flush=True)\n")
            fixture.chmod(0o700)
            env = {**os.environ, "PI_TEAM_PI": str(fixture), "PI_TEAM_HOME": str(project / "client/agent/team")}
            result = subprocess.run([sys.executable, str(project / "client/team"), "--host", "do", "--json",
                                     "-p", "developer", "--check", "test -f expected.txt", "Synthetic long task"],
                                    cwd=work, env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 1, result.stderr)
            response = json.loads(result.stdout)["tasks"][0]
            self.assertEqual(response["error"]["code"], "context")
            self.assertIn("Move bulky input", response["error"]["message"])
            task = json.loads((Path(work) / ".team/tasks.json").read_text())["tasks"][0]
            self.assertEqual((task["status"], task["attempts"], task["last_stop"]), ("blocked", 1, "context"))
            self.assertIn("Move bulky input into workspace files", task["summary"])
            progress = (Path(work) / ".team/progress.jsonl").read_text()
            self.assertNotIn('"event": "retry"', progress)
            self.assertNotIn('"event": "split_failed"', progress)


if __name__ == "__main__": unittest.main()
