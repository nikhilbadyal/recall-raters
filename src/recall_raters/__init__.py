"""
Recall Raters — time-capped ratings for honest Anki reviews.

How it works (rules live in logic.py so they can be unit-tested without Anki):
- The clock starts when a card's question appears and stops when the answer is revealed ("recall latency").
- Each card gets a reading allowance (question words x seconds-per-word) on top of per-rating recall budgets,
  so long cards aren't penalised for needing to be read.
- mode "enforce" (default): too-slow ratings are greyed out; pressing one anyway (mouse, 1-4 keys, Space) is
  refused with a tooltip and the card stays on its answer side, so the back can still be read before choosing
  an allowed rating. mode "record": nothing is blocked.
  Every review's latency is logged in both modes, so budgets can be calibrated from real data meanwhile.
"""
import json
import os
import time

from aqt import gui_hooks, mw
from aqt.utils import tooltip

from . import logic

ADDON_DIR = os.path.dirname(__file__)
# Anki preserves an add-on's user_files/ folder across updates, so the calibration log survives reinstalls.
LOG_PATH = os.path.join(ADDON_DIR, "user_files", "latency_log.jsonl")

# Timing state for the card currently on screen.
_card_id = None    # card being timed; reset after it is answered so learning-step re-shows are timed afresh
_start = 0.0       # when its question first appeared
_reveal = None     # when its answer was first revealed
_limits = None     # logic.limits_for() result for this card
_words = 0         # words on its question side (logged for calibration)


def get_config():
    """Merged, type-safe config (logic.merge_config never raises on bad values)."""
    raw = mw.addonManager.getConfig(__name__) if mw and mw.addonManager else {}
    return logic.merge_config(raw)


def _latency():
    """Recall latency in seconds: until reveal if revealed, otherwise until now."""
    end = _reveal if _reveal is not None else time.time()
    return max(0.0, end - _start)


# ---- JavaScript (runs in the reviewer's bottom bar) ---------------------------------------------------------

# One badge renderer shared by the question and answer phases. Values arrive as a JSON object `RR`.
BADGE_JS = """
function rrBadge(elapsed, RR, finalLabel) {
  var badge = document.getElementById("recall-raters-timer-badge");
  if (!badge) {
    badge = document.createElement("div");
    badge.id = "recall-raters-timer-badge";
    badge.style.cssText = "display:inline-flex;align-items:center;gap:6px;padding:3px 10px;margin:6px auto 2px;"
      + "font:500 12px -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#a1a1aa;"
      + "background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:12px;user-select:none;";
    var host = document.querySelector("#middle") || document.querySelector(".stat") || document.body;
    host.appendChild(badge);
  }
  // After reveal the label is the rating Python enforces (finalLabel), so badge and buttons always agree.
  var label = finalLabel || (elapsed < RR.instant ? "reading…"
    : elapsed <= RR.easy ? "Easy" : elapsed <= RR.good ? "Good" : elapsed <= RR.hard ? "Hard" : "Again");
  var text = elapsed.toFixed(1) + "s · " + label;
  text += RR.capped ? " (too fast to have read the cue)" : " (read " + RR.reading.toFixed(1) + "s)";
  if (RR.mode === "record") text += " · recording";
  badge.textContent = text;
  badge.style.color = label === "Again" ? "#f87171" : "#a1a1aa";
}
"""

QUESTION_JS = BADGE_JS + """
(function () {
  var RR = __RR__;
  if (window.recallRatersTimer) clearInterval(window.recallRatersTimer);
  // Start is passed from Python so a re-render (e.g. after editing the card) continues the same clock.
  var startMs = Date.now() - RR.elapsedMs;
  function tick() { rrBadge((Date.now() - startMs) / 1000, RR); }
  tick();
  window.recallRatersTimer = setInterval(tick, 100);
})();
"""

ANSWER_JS = BADGE_JS + """
(function () {
  var RR = __RR__;
  if (window.recallRatersTimer) { clearInterval(window.recallRatersTimer); window.recallRatersTimer = null; }
  rrBadge(RR.latency, RR, RR.allowedName);
  if (RR.mode !== "enforce") return;

  function queryAllDeep(selector, root) {
    root = root || document;
    var found = Array.from(root.querySelectorAll(selector));
    Array.from(root.querySelectorAll("*")).forEach(function (n) {
      if (n.shadowRoot) found = found.concat(queryAllDeep(selector, n.shadowRoot));
    });
    return found;
  }
  function findButtons() {
    var r = {};
    queryAllDeep("button, .ansbtn, [role='button'], a.btn, [data-ease]").forEach(function (el) {
      var ease = el.getAttribute("data-ease") || el.id || "";
      var text = (el.innerText || el.textContent || "").trim().toLowerCase();
      if (!r[1] && (ease === "1" || ease === "ease1" || text.indexOf("again") >= 0)) r[1] = el;
      if (!r[2] && (ease === "2" || ease === "ease2" || text.indexOf("hard") >= 0)) r[2] = el;
      if (!r[3] && (ease === "3" || ease === "ease3" || text.indexOf("good") >= 0)) r[3] = el;
      if (!r[4] && (ease === "4" || ease === "ease4" || text.indexOf("easy") >= 0)) r[4] = el;
    });
    return r;
  }
  function disable(btn) {
    btn.disabled = true;
    btn.setAttribute("data-recall-raters-disabled", "true");
    ["click", "mousedown", "pointerdown"].forEach(function (evt) {
      btn.addEventListener(evt, function (e) { e.preventDefault(); e.stopImmediatePropagation(); }, true);
    });
    btn.style.setProperty("opacity", "0.15", "important");
    btn.style.setProperty("filter", "grayscale(100%)", "important");
    btn.style.setProperty("pointer-events", "none", "important");
    btn.style.setProperty("cursor", "not-allowed", "important");
  }
  var btns = findButtons();
  for (var ease = RR.allowed + 1; ease <= 4; ease++) if (btns[ease]) disable(btns[ease]);
})();
"""


def _eval_bottom(js):
    """Run JS in the reviewer's bottom bar (the only place the badge and rating buttons live)."""
    if mw and getattr(mw, "bottomWeb", None):
        mw.bottomWeb.eval(js)


def _payload(cfg, **extra):
    data = dict(_limits or {}, mode=cfg["mode"])
    data.update(extra)
    return json.dumps(data)


# ---- Reviewer hooks ------------------------------------------------------------------------------------------

def on_show_question(card):
    """Start (or, for the same unanswered card, continue) the clock and show the live badge."""
    global _card_id, _start, _reveal, _limits, _words
    cfg = get_config()
    if card.id != _card_id:
        # A new card (or a learning-step re-show after answering): fresh clock. Re-renders of the same
        # unanswered card — e.g. after editing it mid-review — keep the original start, so editing can't
        # be used to reset the timer.
        _card_id, _start, _reveal = card.id, time.time(), None
        question = card.question()
        _words = logic.count_words(question)
        _limits = logic.limits_for(_words, cfg, logic.words_to_gap(question))
    elapsed_ms = int((time.time() - _start) * 1000)
    _eval_bottom(QUESTION_JS.replace("__RR__", _payload(cfg, elapsedMs=elapsed_ms)))


def on_show_answer(card):
    """Freeze the clock at the first reveal and, in enforce mode, grey out ratings that are too high."""
    global _reveal
    if card.id != _card_id or _limits is None:
        return
    if _reveal is None:
        # Only the first reveal counts: re-showing the answer (e.g. after an edit) must not add time.
        _reveal = time.time()
    cfg = get_config()
    latency = _latency()
    allowed = logic.max_allowed_ease(latency, _limits, cfg)
    _eval_bottom(ANSWER_JS.replace("__RR__", _payload(
        cfg, latency=round(latency, 2), allowed=allowed, allowedName=logic.EASE_NAMES[allowed],
        capped=logic.instant_capped(latency, _limits))))


def on_will_answer_card(ease_tuple, reviewer, card):
    """
    In enforce mode, refuse a rating the recall time doesn't allow: the card is NOT answered and stays on
    its answer side (so the back can still be read), and a tooltip says which ratings are allowed.
    Logging happens in on_did_answer_card, so refused key presses never reach the calibration log.
    """
    proceed, pressed = ease_tuple
    if not proceed or card.id != _card_id or _limits is None:
        return ease_tuple
    cfg = get_config()
    latency = _latency()
    allowed = logic.max_allowed_ease(latency, _limits, cfg)
    if logic.is_blocked(pressed, allowed, cfg["mode"]):
        choices = " or ".join(logic.EASE_NAMES[e] for e in range(allowed, 0, -1))
        tooltip(f"{logic.EASE_NAMES[pressed]} isn't allowed: recall took {latency:.1f}s "
                f"({logic.EASE_NAMES[pressed]} ≤ {_limit_for(pressed):.1f}s). Press {choices}.")
        return (False, pressed)
    return ease_tuple


def _limit_for(ease):
    return {logic.EASY: _limits["easy"], logic.GOOD: _limits["good"], logic.HARD: _limits["hard"]}.get(ease, 0.0)


def on_did_answer_card(reviewer, card, ease):
    """
    Card actually answered: log it, then forget it so its next appearance (learning step) is timed afresh.
    """
    global _card_id
    if card.id == _card_id and _limits is not None:
        cfg = get_config()
        latency = _latency()
        _log_review(card, latency, ease, logic.max_allowed_ease(latency, _limits, cfg), cfg["mode"])
    _card_id = None


def on_reviewer_end():
    global _card_id
    _card_id = None


def _log_review(card, latency, ease, allowed, mode):
    """Append one JSON line per review — the data the settings dialog uses to suggest budgets."""
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        row = {"ts": int(time.time()), "cid": card.id, "did": card.did, "words": _words,
               "reading": _limits["reading"], "latency": round(latency, 2),
               "pressed": ease, "allowed": allowed, "mode": mode}
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        pass  # logging must never interrupt a review


def read_log():
    try:
        with open(LOG_PATH, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


# ---- Settings dialog -----------------------------------------------------------------------------------------

def show_config_dialog():
    """Settings with decimal inputs, plus a calibration panel driven by the record-mode log."""
    from aqt.qt import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
                        QPushButton, QVBoxLayout)
    cfg = get_config()
    dialog = QDialog(mw)
    dialog.setWindowTitle("Recall Raters Settings")
    dialog.setMinimumWidth(440)
    layout, form = QVBoxLayout(), QFormLayout()

    mode = QComboBox()
    mode.addItems(["record", "enforce"])
    mode.setCurrentText(cfg["mode"])
    form.addRow(QLabel("Mode (record = log only, enforce = cap ratings):"), mode)

    def spin(value, lo, hi, step, decimals=1, suffix=" s"):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setDecimals(decimals)
        s.setSuffix(suffix)
        s.setValue(value)
        return s

    per_word = spin(cfg["reading_seconds_per_word"], 0.0, 1.0, 0.05, 2, " s/word")
    easy = spin(cfg["easy_recall_seconds"], 0.5, 120, 0.5)
    good = spin(cfg["good_recall_seconds"], 0.5, 120, 0.5)
    hard = spin(cfg["hard_recall_seconds"], 0.5, 300, 0.5)
    instant = spin(cfg["instant_reveal_fraction"], 0.0, 1.0, 0.05, 2, "")
    form.addRow(QLabel("Reading allowance per word:"), per_word)
    form.addRow(QLabel("Easy: recall within (after reading):"), easy)
    form.addRow(QLabel("Good: recall within (after reading):"), good)
    form.addRow(QLabel("Hard: recall within (after reading):"), hard)
    form.addRow(QLabel("Instant-reveal cap (share of reading time):"), instant)
    layout.addLayout(form)

    records = read_log()
    suggestion = logic.suggest_recall_budgets(records)
    if suggestion:
        info = (f"Calibration from {suggestion['samples']} recalled reviews: suggested "
                f"Easy {suggestion['easy_recall_seconds']} s · Good {suggestion['good_recall_seconds']} s · "
                f"Hard {suggestion['hard_recall_seconds']} s.")
    else:
        info = f"{len(records)} reviews logged. Suggestions appear after 50 recalled reviews."
    layout.addWidget(QLabel(info))
    if suggestion:
        apply_btn = QPushButton("Apply suggested budgets")

        def apply_suggestion():
            easy.setValue(suggestion["easy_recall_seconds"])
            good.setValue(suggestion["good_recall_seconds"])
            hard.setValue(suggestion["hard_recall_seconds"])
        apply_btn.clicked.connect(apply_suggestion)
        layout.addWidget(apply_btn)

    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.setLayout(layout)

    if dialog.exec():
        mw.addonManager.writeConfig(__name__, {
            "mode": mode.currentText(),
            "reading_seconds_per_word": round(per_word.value(), 2),
            "easy_recall_seconds": round(easy.value(), 1),
            "good_recall_seconds": round(good.value(), 1),
            "hard_recall_seconds": round(hard.value(), 1),
            "instant_reveal_fraction": round(instant.value(), 2),
        })


gui_hooks.reviewer_did_show_question.append(on_show_question)
gui_hooks.reviewer_did_show_answer.append(on_show_answer)
gui_hooks.reviewer_will_answer_card.append(on_will_answer_card)
gui_hooks.reviewer_did_answer_card.append(on_did_answer_card)
gui_hooks.reviewer_will_end.append(on_reviewer_end)

if mw and getattr(mw, "addonManager", None):
    mw.addonManager.setConfigAction(__name__, show_config_dialog)
if mw and hasattr(mw, "form") and hasattr(mw.form, "menuTools"):
    mw.form.menuTools.addAction("Recall Raters Settings...").triggered.connect(show_config_dialog)
