# Recall Raters configuration

The clock runs from the moment a question appears until the answer is revealed. Each card's limits are
**reading allowance + recall budget**, where reading allowance = words on the question × `reading_seconds_per_word`.
Easier: use **Tools → Recall Raters Settings…**, which also shows calibration suggestions.

- **`mode`**: `"enforce"` greys out ratings that are too slow; pressing one anyway — mouse, `1`–`4` or
  `Space` — is refused with a tooltip and the card stays on its answer side; `"record"` blocks nothing. Every review's timing
  is logged in **both** modes, so calibration data builds up while enforcing. (Default: `"enforce"`)
- **`reading_seconds_per_word`**: reading allowance per question word. `0.2` ≈ 300 words/minute — familiar
  cards are re-read fast. (Default: `0.2`)
- **`easy_recall_seconds`**: recall time after reading still allowed for **Easy**. (Default: `1.5`)
- **`good_recall_seconds`**: … for **Good**. (Default: `4.0`)
- **`hard_recall_seconds`**: … for **Hard**; beyond this only **Again** remains. (Default: `8.0`)
- **`instant_reveal_fraction`**: revealing the answer faster than this share of the time needed to read up to
  the first cloze gap (whole question if there's no gap) means the cue wasn't read (recognition, not recall) —
  the rating is capped at **Hard**. (Default: `0.4`)

Review timings are logged to `user_files/latency_log.jsonl` inside the add-on folder (kept across updates).
