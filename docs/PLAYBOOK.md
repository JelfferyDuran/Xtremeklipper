# 📖 PLAYBOOK — Everything We Learned Building This

Hard-won knowledge from building and running this pipeline in production
(Nov 28–30, 2026). Read this before changing anything.

## Why we built our own (the OpusClip test)

We tested OpusClip first on a 41-minute broadcast. It produced 34 clips with
good Spanish karaoke captions — and still failed the economics:

- Free tier: 60 credits/month; **one 41-min video burned 41 credits**
- Exported clips carried a **large watermark** (verified on the frame itself)
- No editing and no numeric virality score on free; project expired in 3 days
- Paid: Starter $15/mo (150 credits), Pro $29/mo

**Verdict:** build our own. The v1 clone matched OpusClip's judgment — its
top-scored moment independently matched OpusClip's #2 clip — at $0 per clip.

## Editor evolution (v1 → v2 → v3)

| Version | What it added | Lesson |
|---|---|---|
| v1 | Vertical 1080×1920 blur-pad, bold captions, energy+keyword scoring | Captions sat over the middle band and covered faces — moved them **low** in v2 |
| v2 | Filled frame, continuous pan, jump cuts (silences >0.5 s cut), punch zooms 1.35×, slow-mo 0.5× on peak lines, fast 1.6× on filler, top hook | Effects must serve the moment, not fight each other — v3 dropped slow/fast where zooms land |
| v3 | **Face snap-zooms** (YuNet): fast in (~5 frames), hold, fast out, aimed at faces and gestures | The style the owner asked for: "zoom to the face, to the gestures — transition-wise" |

### The face-zoom limit (important)

In a wide 720p group shot, faces are 20–45 px wide. A 3.6× zoom crops ~112 px
and upscales it — zooms **land correctly but look soft**. Fix, in order:
1. Prefer moments where the **broadcast camera itself is close** (the detector
   should score close-up shots higher — see HERMES.md backlog).
2. Cap zoom factor by detected face size; small faces get 2×, not 3.6×.

## Audio law

`loudnorm` **upsamples** (96/192 kHz). iOS and TikTok then play the file
**silent** even though levels look fine. Every render must chain
`loudnorm` → `aresample=48000` and be verified with ffprobe
(`sample_rate=48000`). `src/verify.py` enforces this.

## Transcription notes

- faster-whisper `small` transcribed 41 min of Spanish in ~17.5 min on a
  shared VM CPU. `large-v3` is better but much slower; `small` + human
  approval is the right trade.
- Whisper typos happen in captions (e.g. "atrascar" for "atracar"). The
  approval step is where a human eye catches them; a caption-correction
  dictionary is on the backlog.
- **Pin `av==12.3.0`** (PyAV). Newer PyAV breaks faster-whisper decoding.

## Rights matrix (verified Nov 29, 2026)

The show's production announced (Oct 16, 2026) that creators may clip and
monetize on **TikTok, Instagram, Facebook and X**. **YouTube is exclusive**
to the show's own channel under its contract.

Proof of the YouTube rule: of three test Shorts uploaded to the owner's own
channel, two stayed public and one was **blocked globally** by a content
claim ("Casa de Alofoke - 2026-11-27"). YouTube stated it was **not a
copyright strike** and the channel was unaffected — but the route is closed
for raw clips. A transformative reaction/commentary format (owner on camera,
clips as short excerpts) is the only YouTube lane worth discussing, and the
whitelist request to the media group is the only route to raw clips there.

**Never** use detection-evasion tricks (mirroring, pitch shift, borders) to
sneak raw clips onto YouTube. It risks the channel and it isn't how we work.

## Takedown drill (learned live, Nov 29, 2026)

When the owner ordered two published clips down:

- Instagram's connector archive command was **disabled server-side** (403
  `query_not_allowed`) — the fallback was the browser UI.
- Facebook's connector has **no delete** for personal posts — browser UI again.
- Browser removal died at a 2FA code step once; the Instagram Reel was
  already down by then, the Facebook Reels were not. **Verify per platform
  and report the true state of each** — never a blanket "done".

## Operating economics

- Render time: ~4–5 min per 60 s clip (v1) on a small shared VM; v3 face
  detection adds sampling cost. A GPU or a bigger box cuts this hard.
- Watcher storage: 10-min chunks at 720p ≈ 350–450 MB each; 12 h retention
  ≈ 25–32 GB. Budget disk accordingly.
