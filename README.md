# ⏱️ Recall Raters

Anki add-on that prevents rating inflation during flashcard reviews. **Recall Raters** dynamically greys out rating buttons (**Easy**, **Good**, **Hard**, **Again**) as your review timer ticks and enforces the same time caps in the backend so keyboard shortcuts can't bypass them.

Built for high-density exams (**UPSC**, **USMLE/NEET-PG**, **Law**, **Languages**) where fast, reflex-level recall matters.

---

## 📦 Installation

### AnkiWeb (Recommended)
1. Open **Anki** (`23.10+`).
2. Go to **Tools → Add-ons → Get Add-ons…**
3. Enter code **`989007542`** (from the [AnkiWeb listing](https://ankiweb.net/shared/info/989007542)) and click **OK**.
4. Restart Anki.

### `.ankiaddon` Package (Offline / Pre-release)
1. Download `recall_raters.ankiaddon` from [GitHub Releases](https://github.com/nikhilbadyal/recall-raters/releases/latest) (or the rolling `latest` pre-release for bleeding-edge `main` builds).
2. In Anki, go to **Tools → Add-ons**.
3. Drag and drop `recall_raters.ankiaddon` into the window (or click **Install from file…**).
4. Restart Anki.

---

## 🎯 How ratings are capped

The clock runs from the moment the **question appears** until you **reveal the answer**. Because that includes reading time, every card gets a **reading allowance** (words on the question × `0.2 s`, ≈ 300 wpm for familiar cards) on top of a recall budget:

- **Easy**: reading + 1.5 s (8-word card: **3.1 s** · 24-word card: **6.3 s**)
- **Good**: reading + 4 s (8-word card: **5.6 s** · 24-word card: **8.8 s**)
- **Hard**: reading + 8 s (8-word card: **9.6 s** · 24-word card: **12.8 s**)
- **Again**: anything slower

**Instant reveal:** revealing faster than 40% of the time needed to read **up to the first cloze gap** means the cue wasn't read, so the answer was only *recognised* — the rating is capped at **Hard** and the badge says *"too fast to have read the cue"*. (A gap early in a long sentence — "Simon Commission was sent in the year [...]" — only needs those first words read, so a fast reveal there counts as real recall.)

---

## ✨ Features

- **Enforced from day one, logged in parallel.** `enforce` (default) greys out too-slow ratings and caps the rest; every review's timing is logged in both modes so calibration data builds automatically. Switch to `record` mode to log without blocking.
- **Honest ratings, answer stays readable.** In `enforce` mode a too-high rating — mouse, `1`–`4`, or `Space` — is **refused**: the card stays on its answer side and a tooltip explains which ratings are allowed, e.g. *"Good isn't allowed: recall took 12.1s (Good ≤ 8.8s). Press Hard or Again."*
- **Self-calibrating budgets.** After 50 recalled reviews, **Tools → Recall Raters Settings…** suggests recall budgets (25th / 60th / 90th percentile of recall time beyond reading) with one click to apply.
- **Tamper-resistant clock.** Editing a card mid-review or re-showing the answer doesn't reset or extend the timer.
- **FSRS & SM-2 compatible**, built on native `gui_hooks` for **Anki 23.10+**.

---

## ⚙️ Configuration

Open **Tools → Recall Raters Settings…** (or **Tools → Add-ons → Config**). Defaults:

```json
{
  "mode": "enforce",
  "reading_seconds_per_word": 0.2,
  "easy_recall_seconds": 1.5,
  "good_recall_seconds": 4.0,
  "hard_recall_seconds": 8.0,
  "instant_reveal_fraction": 0.4
}
```

Review timings are logged to `user_files/latency_log.jsonl` inside the add-on folder; Anki preserves `user_files/` and `meta.json` across updates.

---

## 🛠️ Building from Source

```bash
git clone https://github.com/nikhilbadyal/recall-raters.git
cd recall-raters

python3 scripts/build_addon.py            # build dist/recall_raters.ankiaddon
python3 scripts/build_addon.py --install  # build, stop Anki, and install locally
python3 -m unittest discover tests -v     # run unit tests for timing rules
```

Pass `--no-kill` to skip closing Anki, or `--install-dir "/path/to/Anki2/addons21"` for a custom directory. Reinstalls preserve `meta.json` and `user_files/`.

Pushes to `main` update the rolling `latest` pre-release; pushing a SemVer `v*` tag (e.g. `v1.1.1`) publishes a stable GitHub Release and updates AnkiWeb listing `989007542` via [GitHub Actions](https://github.com/nikhilbadyal/recall-raters/blob/main/.github/workflows/build-release.yml).

**Cutting a release:**
1. Bump `"human_version"` (and `"mod"` via `date +%s`) in `src/recall_raters/manifest.json`.
2. Commit and push to `main`: `git commit -am "chore: release vX.Y.Z" && git push origin main`.
3. Tag and push: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`. CI updates AnkiWeb `989007542` and moves GitHub's **Latest** badge automatically.

---

## 💬 Support & License

- **Bugs & feature requests:** [GitHub Issues](https://github.com/nikhilbadyal/recall-raters/issues)
- **Source code:** [github.com/nikhilbadyal/recall-raters](https://github.com/nikhilbadyal/recall-raters)
- **License:** [MIT License](https://github.com/nikhilbadyal/recall-raters/blob/main/LICENSE)
