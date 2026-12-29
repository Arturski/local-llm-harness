#!/usr/bin/env python3
"""Regression checks for promotion and rollback state in harness-update."""
import importlib.machinery, importlib.util, os, unittest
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


if __name__ == "__main__": unittest.main()
