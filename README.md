# 🎬 Alofoke Clipper — Live-to-Viral Clip Pipeline

**Turn a 24/7 live reality stream into clean, vertical, ready-to-post clips — automatically.**
Built for *La Casa de Alofoke 3* (Alofoke Radio Show), designed for any long-form live show.

No subscriptions. No watermarks. No cloud lock-in. Your machine, your clips, your rules.

---

## Why this exists

Paid clippers charge monthly, burn credits per video, stamp your clips with a
watermark, and still make you do the hunting. This pipeline does the whole job
itself: it **watches the live stream**, **finds the moments**, **edits them like
a human editor** (face zooms, captions, hooks), **censors what shouldn't air**,
and **queues everything for one-tap human approval** before anything is posted.

## The pipeline

```
 📡 WATCH        🔎 DETECT        ✂️ EDIT          🛡️ CENSOR        👆 APPROVE       🚀 POST
 watcher.py  →   detect.py   →   clipper3.py  →   content filter →  human tap  →   TikTok · IG
 rolling 10-min  transcript +    face snap-zooms   sensual/explicit  nothing posts   FB · X
 chunks          viral scoring   captions + hook   auto-cut/reject   without it      (never YT*)
```

\* The show's production allows clipping and monetization on TikTok, Instagram,
Facebook and X. YouTube distribution is exclusive to the original channel —
this pipeline respects that by design.

## Highlights

- **Face-tracking snap zooms** — YuNet face detection finds faces and gestures;
  the editor punches in fast (5 frames), holds, and snaps back out, transition-style.
- **Editorial captions** — burned-in, lower-third, keyword-highlighted, plus a
  3-second hook headline. Spanish-first (faster-whisper, `small` model).
- **Broadcast-safe audio** — `loudnorm` **always** followed by `aresample=48000`
  and verified with ffprobe. (Skip that step and TikTok/iOS play your clip silent.)
- **Content-safety filter, built in** — a standing ruleset rejects woman-centered
  or explicit windows and marks sensual/seductive segments to be **cut out of any
  kept clip**. Family-safe output is a feature, not an afterthought.
- **Human-in-the-loop** — detection proposes, a human disposes. Nothing is
  published without an explicit approval tap.
- **Proven in production** — the detector, run on a 41-minute test broadcast,
  rejected the exact segment the owner later ordered taken down on sight, and
  passed the clean comedy segments. The distribution stage has published and
  verified real Reels on Instagram and Facebook.

## Quick start

```bash
git clone https://github.com/JelfferyDuran/Xtremeklipper.git
cd Xtremeklipper
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# YuNet face model (232 KB) from OpenCV Zoo:
mkdir -p src/models
curl -L -o src/models/face_detection_yunet_2023mar.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
```

**Clip a recorded video (v3 editor):**

```bash
python3 src/clipper3.py input.mp4 --out out/ --start 1080 --length 60
```

**Watch a live stream:**

```bash
# YouTube bot-walls datacenter IPs: export cookies.txt from your browser once.
python3 src/watcher.py --cookies cookies.txt
```

**Score + filter a transcript:**

```bash
python3 src/detect.py transcript.json --top 8
# → queue/candidates.json with CLEAN / REVIEW / REJECTED per window
```

## Repository map

| File | What it does |
|---|---|
| `src/watcher.py` | Resolves the live stream, records rolling chunks (12 h retention) |
| `src/detect.py` | Viral scoring + content-safety filter + per-segment censor marks |
| `src/clipper.py` | v1 editor — blur-pad vertical, bold captions |
| `src/clipper2.py` | v2 editor — pan, jump cuts, punch zooms, slow/fast motion |
| `src/clipper3.py` | v3 editor — face/gesture snap zooms (current) |
| `src/render_queue.py` | Glue: cuts CLEAN windows (censor segments removed) into the render queue |
| `src/captions.py` | Per-platform caption sidecars with credit + hashtags |
| `src/verify.py` | The gate: 1080×1920, h264, **48000 Hz** or the clip doesn't ship |
| `config.example.json` | Every tunable in one place — show, watcher, detector, render, distribution |
| `SKILL.md` | The pipeline packaged as an agent skill |
| `AGENT.md` | A ready-to-run agent definition (job, tools, rules, outcomes) |
| `HERMES.md` | Enhancement guide + backlog for the resident agent who runs it |
| `docs/PLAYBOOK.md` | Everything learned in production: the OpusClip test, editor evolution, rights matrix, takedown drill |
| `docs/CONTENT_RULES.md` | The standing content law, and how the filter enforces it |
| `docs/DISTRIBUTION.md` | Per-platform field guide (IG, FB, TikTok, X — and why not YouTube) |
| `docs/TROUBLESHOOTING.md` | Bot-walls, the silent-audio trap, PyAV pin, approval expiry |
| `examples/` | Real detector output from the test broadcast |

## The rules it lives by

1. **Clean content only** — funny and viral, never explicit; respect the audience.
2. **Approval before publishing** — always. Automation proposes; the owner decides.
3. **Credit the source** — every caption credits the original show.
4. **Verify, don't claim** — a clip is "posted" only when the platform confirms it.

## Roadmap

- [ ] Live chat-velocity signal in the viral score
- [ ] One-tap approval board (mobile)
- [ ] TikTok/X native upload connectors
- [ ] Multi-show profiles (any live URL, any language)

## License

MIT — see [LICENSE](LICENSE).

---

*Built by **Kingdom Financial Services** — Kearny, NJ. If this pipeline saves
you a subscription, star the repo and tell a creator.*
