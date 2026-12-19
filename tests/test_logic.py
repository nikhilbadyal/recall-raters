"""
Unit tests for the pure timing rules (src/recall_raters/logic.py). Run: python -m unittest discover tests

logic.py is loaded by file path because importing the recall_raters package would import aqt (Anki), which
isn't available outside Anki.
"""
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "rr_logic", Path(__file__).resolve().parent.parent / "src" / "recall_raters" / "logic.py")
logic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(logic)

CFG = logic.merge_config({})


class CountWords(unittest.TestCase):
    def test_strips_css_script_and_tags(self):
        html = "<style>.card{font:20px}</style><script>var x=1</script><b>Article</b> 14 &nbsp;equality"
        self.assertEqual(logic.count_words(html), 3)

    def test_counts_cloze_gap_as_a_word(self):
        self.assertEqual(logic.count_words("Article [...] Equality Before Law"), 5)

    def test_words_to_first_gap(self):
        q = "Simmon Commission was sent in the year [...], which was protest and police did lathi charge"
        self.assertEqual(logic.words_to_gap(q), 8)
        self.assertEqual(logic.words_to_gap("Cause of 3rd Battle of Panipat in 1761"), 8)  # no gap: whole question


class Limits(unittest.TestCase):
    def test_reading_allowance_scales_with_words(self):
        short, long_ = logic.limits_for(8, CFG), logic.limits_for(24, CFG)
        self.assertEqual(short["reading"], 1.6)
        self.assertEqual(long_["reading"], 4.8)
        self.assertEqual(long_["good"], 8.8)  # 4.8 s reading + 4 s recall

    def test_rating_brackets(self):
        lim = logic.limits_for(8, CFG)  # reading 1.6 -> easy 3.1, good 5.6, hard 9.6
        self.assertEqual(logic.max_allowed_ease(3.0, lim, CFG), logic.EASY)
        self.assertEqual(logic.max_allowed_ease(5.0, lim, CFG), logic.GOOD)
        self.assertEqual(logic.max_allowed_ease(9.0, lim, CFG), logic.HARD)
        self.assertEqual(logic.max_allowed_ease(30.0, lim, CFG), logic.AGAIN)

    def test_long_card_is_not_punished_for_reading(self):
        # 24-word card answered in 8 s: 4.8 s reading + 3.2 s recall -> Good, where flat 2/5/10 s would say Hard.
        self.assertEqual(logic.max_allowed_ease(8.0, logic.limits_for(24, CFG), CFG), logic.GOOD)

    def test_instant_reveal_is_capped_at_hard(self):
        lim = logic.limits_for(24, CFG)  # no gap: cue = 24 words = 4.8 s; 40% = 1.92 s
        self.assertEqual(logic.max_allowed_ease(1.0, lim, CFG), logic.HARD)
        self.assertEqual(logic.max_allowed_ease(3.0, lim, CFG), logic.EASY)

    def test_early_gap_fast_reveal_is_real_recall(self):
        # The Simon Commission card: 23 words, gap after 8. Revealed at 1.8 s -> Easy, not capped.
        lim = logic.limits_for(23, CFG, gap_words=8)  # instant threshold 0.4 * 8 * 0.2 = 0.64 s
        self.assertFalse(logic.instant_capped(1.8, lim))
        self.assertEqual(logic.max_allowed_ease(1.8, lim, CFG), logic.EASY)
        self.assertEqual(logic.max_allowed_ease(0.5, lim, CFG), logic.HARD)


class Blocking(unittest.TestCase):
    def test_enforce_refuses_only_ratings_above_allowed(self):
        self.assertTrue(logic.is_blocked(logic.GOOD, logic.HARD, "enforce"))
        self.assertFalse(logic.is_blocked(logic.HARD, logic.HARD, "enforce"))
        self.assertFalse(logic.is_blocked(logic.AGAIN, logic.AGAIN, "enforce"))

    def test_record_mode_never_blocks(self):
        self.assertFalse(logic.is_blocked(logic.EASY, logic.AGAIN, "record"))


class Config(unittest.TestCase):
    def test_bad_values_fall_back_to_defaults(self):
        cfg = logic.merge_config({"mode": "nonsense", "easy_recall_seconds": "abc", "good_recall_seconds": 5})
        self.assertEqual(cfg["mode"], "enforce")
        self.assertEqual(cfg["easy_recall_seconds"], 1.5)
        self.assertEqual(cfg["good_recall_seconds"], 5.0)


class Suggestions(unittest.TestCase):
    def test_needs_fifty_recalled_reviews(self):
        rows = [{"latency": 5.0, "reading": 2.0, "pressed": 3}] * 49
        self.assertIsNone(logic.suggest_recall_budgets(rows))

    def test_ignores_again_and_orders_budgets(self):
        rows = [{"latency": 2.0 + i / 10, "reading": 2.0, "pressed": 3} for i in range(100)]
        rows += [{"latency": 99.0, "reading": 2.0, "pressed": 1}] * 50  # failures must not inflate budgets
        s = logic.suggest_recall_budgets(rows)
        self.assertEqual(s["samples"], 100)
        self.assertLess(s["easy_recall_seconds"], s["good_recall_seconds"])
        self.assertLess(s["good_recall_seconds"], s["hard_recall_seconds"])
        self.assertLess(s["hard_recall_seconds"], 10)


if __name__ == "__main__":
    unittest.main()
