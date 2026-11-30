---
name: alofoke-clipper
description: Run the live-to-viral clip pipeline for La Casa de Alofoke 3 (or any 24/7 live show): watch the stream, detect viral moments, censor unsafe content, edit vertical clips with face zooms and captions, queue them for human approval, and distribute to TikTok/Instagram/Facebook/X. Use when the user asks to clip the live show, find viral moments, run the watcher, review the clip queue, or post approved clips.
---

# Alofoke Clipper — Skill

## Purpose

Operate the full clipping pipeline end to end while enforcing two standing
rules: **clean content only** and **nothing publishes without the owner's
explicit approval**.

## When to use

- "Clip the Casa", "find viral moments", "what happened on the live?"
- Starting or checking the stream watcher
- Reviewing, approving, or posting queued clips
- Any new long-form live show the owner wants clipped

## Workflow

1. **Watch** — `src/watcher.py` records the live stream in rolling 10-minute
   chunks (`chunks/`, 12 h retention). YouTube requires a one-time
   `cookies.txt` export from the owner's browser; without it the resolve is
   bot-walled — say so plainly instead of retrying blindly.
2. **Detect** — transcribe each chunk with faster-whisper (`small`, Spanish),
   then `src/detect.py` scores 60-second windows (density + keyword boosts)
   and applies the content filter. Output: `queue/candidates.json`.
3. **Filter (hard gate)** — a window is:
   - `REJECTED` if it matches explicit terms, seductive patterns, or is
     woman-centered (≥2 woman-focus flags). Never render these.
   - `REVIEW` if it carries a single flag. Render only with the owner's eye on it.
   - `CLEAN` otherwise. Eligible to render.
   Segments matching sensual/seductive patterns inside a kept window are
   listed in `censor_segments` and must be **cut** during editing.
4. **Edit** — build render sources with `src/render_queue.py` (cuts
   `censor_segments` out of kept windows), render with `src/clipper3.py`
   (face snap-zooms, lower-third captions, top hook), generate caption
   sidecars with `src/captions.py`. Audio chain is mandatory: `loudnorm` →
   `aresample=48000` → gate with `src/verify.py` before the clip is
   called done.
5. **Approve** — present each rendered clip to the owner (preview + topic +
   window time). Only an explicit tap/yes moves it to `approved/`.
   Silence is not approval.
6. **Distribute** — post approved clips to TikTok, Instagram, Facebook, X.
   **Never YouTube** (exclusive to the original show). Credit the show in
   every caption. Verify each post from the platform's own receipt/URL
   before reporting it as published; a "processing" state is not "posted".

## Editor law (standing, non-negotiable)

- **Captions sit LOW — never in the middle of the frame.** Middle captions
  cover faces and look amateur; this was the v1 flaw and the owner called
  it out again on Nov 30, 2026 after a v1 render was posted by mistake.
  Lower-third captions, hook on top for 3 s, always. Never ship a render
  whose captions cross the middle band — check a frame before approving.
- Zooms go to faces and gestures, fast in and fast out, transition-style.
- Only the current editor (v3) produces postable renders. **Never post a
  v1/v2 render** — re-render the window with v3 first.

## Content rules (standing, non-negotiable)

- Funny and viral, but **clean**: no woman-centered content, no sensual
  scenes, no seductive messages — the owner respects his wife and his
  audience. When in doubt, reject; false rejects are acceptable, false
  passes are not.
- If the owner orders a published clip taken down, do it immediately on
  every platform it reached, verify removal per platform, and report the
  true state of each (never claim a takedown you didn't verify).

## Failure handling

- Stream offline or resolve blocked → report once, keep the watcher
  retrying on its own loop, do not invent alternate sources.
- A platform write that times out or returns an uncertain state → read it
  back before any retry; never double-post to "make sure".
- Approval expired/unanswered → the action did not happen; say so and wait
  for the owner to re-authorize.

## Report format

Per cycle, one short message: watcher status, new CLEAN candidates (topic +
timestamp), clips awaiting approval, clips posted (with links). No walls of
text; the owner decides one item at a time.
