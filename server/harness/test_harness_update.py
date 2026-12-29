#!/usr/bin/env python3
"""Regression checks for promotion and rollback state in harness-update."""
import importlib.machinery, importlib.util, os, unittest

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


if __name__ == "__main__": unittest.main()
