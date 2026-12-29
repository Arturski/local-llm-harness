#!/usr/bin/env python3
"""Checks that benchmark reports score only the final answer when one is present."""
import unittest
from knowledge_report import rescore


class FinalAnswerScoring(unittest.TestCase):
    def test_intermediate_match_cannot_rescue_wrong_final(self):
        rows = [{"q": "q1", "final": "The answer is Ottawa.", "said": "Canberra. Then I changed my mind."}]
        self.assertEqual(rescore(rows, {"q1": ["Canberra"]})[0]["verdict"], "wrong")

    def test_legacy_rows_use_saved_final_answer(self):
        rows = [{"q": "q1", "final": "Canberra", "said": "Ottawa; I do not know."}]
        self.assertEqual(rescore(rows, {"q1": ["Canberra"]})[0]["verdict"], "right")


if __name__ == "__main__": unittest.main()
