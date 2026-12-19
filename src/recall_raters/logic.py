"""
Pure timing rules for Recall Raters, kept free of any Anki/Qt import so they can be unit-tested with plain
Python (tests/test_logic.py) and reused by both the live UI and the backend enforcement hook.

Core idea: the clock starts when the question appears, so the time a card *allows* is
    reading allowance (words on the question side x seconds-per-word) + a recall budget per rating.
Long cards therefore aren't punished for needing to be read, while slow *recall* still is.
"""
import html
import re
import statistics

# Anki ease numbers, named for readability.
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
EASE_NAMES = {AGAIN: "Again", HARD: "Hard", GOOD: "Good", EASY: "Easy"}

# Defaults for UPSC-style review: cards being reviewed are already familiar, so they're re-read fast
# (~300 wpm -> 0.2 s/word); then 1.5 s / 4 s / 8 s of recall. "Hard" stays under ~13 s even on a 24-word
# card, in line with the ~15-20 s per statement that Prelims allows. Calibrate later from the log.
DEFAULTS = {
    "mode": "enforce",  # "enforce" = disable + cap ratings; "record" = log only. Logging happens in both.
    "reading_seconds_per_word": 0.2,
    "easy_recall_seconds": 1.5,
    "good_recall_seconds": 4.0,
    "hard_recall_seconds": 8.0,
    # Revealing faster than this share of the time needed to read *up to the first cloze gap* means the cue
    # wasn't read, so the answer could only be *recognised*, not recalled — such reviews are capped at Hard.
    "instant_reveal_fraction": 0.4,
}

_STYLE_OR_SCRIPT = re.compile(r"<(style|script)\b.*?</\1>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
# Words plus Anki's cloze placeholder "[...]" (which the reader still has to parse as a gap).
_WORD = re.compile(r"\[\.\.\.\]|[\w'’-]+", re.U)


def count_words(question_html):
    """Count readable words on a rendered question side (CSS/JS and HTML tags removed)."""
    text = _STYLE_OR_SCRIPT.sub(" ", question_html or "")
    text = html.unescape(_TAG.sub(" ", text))
    return len(_WORD.findall(text))


def words_to_gap(question_html):
    """
    Words a reader must get through to reach the first cloze gap "[...]" (gap included); the whole question
    when there is no gap. "Simon Commission was sent in the year [...], which ..." needs 8 words, not 23:
    the answer is cued before the rest of the sentence, so fast reveals there are genuine recall.
    """
    text = _STYLE_OR_SCRIPT.sub(" ", question_html or "")
    tokens = _WORD.findall(html.unescape(_TAG.sub(" ", text)))
    return tokens.index("[...]") + 1 if "[...]" in tokens else len(tokens)


def merge_config(user):
    """User config over defaults, with types coerced so a malformed value can never crash the reviewer."""
    user = user or {}
    cfg = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        if key not in user:
            continue
        try:
            cfg[key] = type(default)(user[key])
        except (TypeError, ValueError):
            pass  # keep the default for an unparsable value
    if cfg["mode"] not in ("record", "enforce"):
        cfg["mode"] = DEFAULTS["mode"]
    return cfg


def limits_for(words, cfg, gap_words=None):
    """
    Absolute second limits for this card: {'reading', 'instant', 'easy', 'good', 'hard'}.
    Rating limits use the whole question (generous); the instant-reveal threshold uses only the words up to
    the first gap (gap_words), because that's all that must be read before the answer is cued.
    """
    per_word = cfg["reading_seconds_per_word"]
    reading = round(words * per_word, 2)
    cue = words if gap_words is None else min(gap_words, words)
    return {
        "reading": reading,
        "instant": round(cfg["instant_reveal_fraction"] * cue * per_word, 2),
        "easy": round(reading + cfg["easy_recall_seconds"], 2),
        "good": round(reading + cfg["good_recall_seconds"], 2),
        "hard": round(reading + cfg["hard_recall_seconds"], 2),
    }


def instant_capped(latency, limits):
    """True when the answer was revealed before the cue could have been read (recognition, not recall)."""
    return latency < limits["instant"]


def max_allowed_ease(latency, limits, cfg):
    """Highest rating the recall latency (question shown -> answer revealed) still permits."""
    if latency <= limits["easy"]:
        best = EASY
    elif latency <= limits["good"]:
        best = GOOD
    elif latency <= limits["hard"]:
        best = HARD
    else:
        best = AGAIN
    if instant_capped(latency, limits):
        best = min(best, HARD)
    return best


def is_blocked(pressed, allowed, mode):
    """
    True when a rating must be refused: enforce mode and a rating above what the recall time allows.
    A refused rating is not answered — the card stays on its answer side so the back can still be read,
    and the user picks an allowed rating (auto-answering with a lower rating skipped the back entirely).
    """
    return mode == "enforce" and pressed > allowed


def suggest_recall_budgets(records):
    """
    Suggest recall budgets from logged reviews (record mode). Uses only reviews he rated Hard or better,
    i.e. ones he actually recalled, and their recall time beyond the reading allowance:
    Easy = 25th percentile, Good = 60th, Hard = 90th. Returns None until there are 50+ usable reviews,
    because percentiles over a handful of cards would just encode noise.
    """
    extra = [r["latency"] - r["reading"] for r in records
             if r.get("pressed", 0) >= HARD and r.get("latency") is not None and r.get("reading") is not None]
    extra = [max(0.0, x) for x in extra]
    if len(extra) < 50:
        return None
    q = statistics.quantiles(extra, n=100)
    return {
        "samples": len(extra),
        "easy_recall_seconds": round(q[24], 1),
        "good_recall_seconds": round(q[59], 1),
        "hard_recall_seconds": round(q[89], 1),
    }
