# ⏱️ Recall Raters - Timed Ratings for Anki

Anki add-on designed to eliminate self-deception during flashcard reviews. **Recall Raters** dynamically disables rating buttons (**Easy**, **Good**, **Hard**, **Again**) in real-time as your review timer ticks and enforces backend time caps to prevent cheating via keyboard shortcuts.

Ideal for high-density competitive exams (**UPSC**, **USMLE/NEET-PG**, **Law**, **Languages**) where rapid, reflex-level factual retrieval is mandatory.

---

## 🎯 How ratings are capped

The clock runs from the moment the **question appears** until you **reveal the answer**. Because that includes
reading time, every card gets a **reading allowance** (words on the question × `0.2 s`, ≈ 300 wpm for familiar
cards) on top of a recall budget:

- **Easy**: reading + 1.5 s (8-word card: **3.1 s** · 24-word card: **6.3 s**)
- **Good**: reading + 4 s (8-word card: **5.6 s** · 24-word card: **8.8 s**)
- **Hard**: reading + 8 s (8-word card: **9.6 s** · 24-word card: **12.8 s**)
- **Again**: anything slower

**Instant reveal:** revealing faster than 40% of the time needed to read **up to the first cloze gap** means the
cue wasn't read, so the answer was only *recognised* — the rating is capped at **Hard** and the badge says
*"too fast to have read the cue"*. (A gap early in a long sentence — "Simon Commission was sent in the year [...]" —
only needs those first words read, so a fast reveal there counts as real recall.)

---

## ✨ Features

- **Enforced from day one, recorded in parallel.** `enforce` (default) greys out too-slow ratings and caps the
  rest; every review's timing is logged either way, so calibration data builds up while enforcing. `record`
  mode blocks nothing (useful for trying it out).
- **Honest ratings, and the back stays readable.** In `enforce` mode a too-high rating — mouse, `1`–`4` or
  `Space` — is **refused**: the card stays on its answer side and a tooltip says what's allowed, e.g.
  *"Good isn't allowed: recall took 12.1s (Good ≤ 8.8s). Press Hard or Again."*
- **Calibration from your own data.** After 50 recalled reviews, **Tools → Recall Raters Settings…** suggests
  recall budgets (25th / 60th / 90th percentile of your recall time beyond reading) with one click to apply.
- **Tamper-resistant clock.** Editing a card mid-review or re-showing the answer doesn't reset or extend the timer.
- **FSRS & SM-2 compatible**, built on native `gui_hooks`.

---

## 📦 Installation Guide

### Option 1: Install from AnkiWeb (Recommended)
1. Open **Anki**.
2. Go to **Tools** ➔ **Add-ons** ➔ **Get Add-ons…**
3. Enter code **`989007542`** (from the [AnkiWeb listing](https://ankiweb.net/shared/info/989007542)) and click **OK**.
4. Restart Anki.

---

### Option 2: Install via `.ankiaddon` Package
1. Download the latest `recall_raters.ankiaddon` from [GitHub Releases](https://github.com/nikhilbadyal/recall-raters/releases/latest).
2. In Anki, go to **Tools** ➔ **Add-ons**.
3. Drag and drop the `recall_raters.ankiaddon` file into the Add-ons window (or click **Install from file...**).
4. Restart Anki.

---

### Option 3: Direct Folder Installation (Manual)
1. Open **Anki**.
2. Go to **Tools** ➔ **Add-ons** (or press `Ctrl+Shift+A` / `Cmd+Shift+A`).
3. Click **View Files** at the bottom right to open Anki's `addons21` directory.
4. Create a new folder named `recall_raters`.
5. Copy all files from `src/recall_raters/` into `addons21/recall_raters/`:
   - `__init__.py`
   - `logic.py`
   - `manifest.json`
   - `config.json`
   - `config.md`
6. Restart Anki.

---

## ⚙️ Configuration

Use **Tools → Recall Raters Settings…** (or Tools → Add-ons → Config). Defaults:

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

Timings are logged to `user_files/latency_log.jsonl` in the add-on folder; Anki keeps `user_files/` across updates.

---

## 🛠️ Building & Auto-Installing

To build the `.ankiaddon` package from source and optionally auto-install it to your local Anki application:

```bash
# Clone the repository
git clone https://github.com/nikhilbadyal/recall-raters.git
cd recall-raters

# 1. Build the .ankiaddon package only
python3 scripts/build_addon.py

# 2. Build, kill running Anki instance, and auto-install
python3 scripts/build_addon.py --install

# 3. Build & install without killing running Anki instance
python3 scripts/build_addon.py --install --no-kill

# 4. Build AND install to a custom target directory
python3 scripts/build_addon.py --install-dir "/Users/nikhil/Library/Application Support/Anki2/addons21"
```

The compiled package will be saved in `dist/recall_raters.ankiaddon`, and `--install` / `--install-dir` will automatically copy the add-on files to your Anki `addons21` directory. Your saved settings (`meta.json`) and timing log (`user_files/`) are preserved across reinstalls.

---

## 🤖 CI/CD Workflow

The repository includes pre-configured GitHub Actions workflows:
- **`build-release.yml`**: Automatically builds the `.ankiaddon` archive on every push and PR, updates a rolling **`latest`** pre-release on every push to `main`, creates stable GitHub Releases on SemVer `v*` tags (e.g. `v1.1.0`), and publishes to **AnkiWeb** on `v*` tags or manual dispatch.
  - **Required Secrets**:
    - `ANKIWEB_USERNAME`: Your AnkiWeb account username/email.
    - `ANKIWEB_PASSWORD`: Your AnkiWeb account password.
  - **Optional Variables / Secrets**:
    - `ANKIWEB_ADDON_ID`: The numeric code assigned by AnkiWeb after the first upload (set this to update the existing add-on instead of creating a duplicate).
- **`lint.yml`**: Runs `flake8` static analysis and the unit tests for the timing rules (`python -m unittest discover tests`).

---

## 📄 License

Distributed under the [MIT License](https://github.com/nikhilbadyal/recall-raters/blob/main/LICENSE).
