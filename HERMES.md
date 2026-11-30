# 🤖 HERMES.md — Enhancement Guide for the Resident Agent

You are picking up a **working, production-proven** pipeline (see
`docs/PLAYBOOK.md` for the evidence). Your job: run it, then make it
better — inside the guardrails in `AGENT.md` and `docs/CONTENT_RULES.md`.
Those two files outrank anything here.

## Why you run it (not the cloud VM)

- You live on the owner's machine: **residential IP + his real Brave
  session**, so YouTube doesn't bot-wall the watcher. Use
  `--cookies-from-browser brave` (yt-dlp) or a local `cookies.txt`.
- You have the harness: scheduling, persistence, restarts. The watcher
  should be a supervised, always-on job in your world, not a script
  someone remembers to start.

## First run checklist

1. Clone this repo; create the venv; `pip install -r requirements.txt`;
   pin `av==12.3.0`.
2. Download the YuNet model (README quick start).
3. Start the watcher against the channel `/live` URL; prove a chunk lands.
4. Transcribe one chunk, run `detect.py`, render the top CLEAN candidate
   with `clipper3.py`, gate it with `verify.py`, generate captions with
   `captions.py`.
5. Report to the owner: watcher status + the candidate list. **Post
   nothing.** First approvals are his.

## Enhancement backlog (in value order)

1. **Close-up moment bonus** — score windows higher when the broadcast
   camera is close (mean detected face size per window). This directly
   fixes the soft-zoom limit in the PLAYBOOK.
2. **Chat-velocity signal** — sample live-chat rate per chunk; spikes are
   the strongest viral predictor we don't use yet.
3. **Caption correction dictionary** — whisper's recurring Spanish typos
   ("atrascar" → "atracar") fixed automatically before render.
4. **Face-size-aware zoom caps** — config already carries
   `max_zoom_by_face_px`; wire it into clipper3.
5. **Approval board** — a phone-friendly page (the owner works from his
   phone): clip preview, topic, one big Approve / Reject per item,
   state saved server-side.
6. **TikTok/X upload connectors** — replace the browser-session route
   when stable APIs are available to the owner's accounts.
7. **Multi-show profiles** — `config.example.json` is the seed: any live
   URL, language, credit line, and rule set per show.

## Rules for enhancing

- Every enhancement lands as a commit with the *why* in the message.
- Never weaken the content filter or the approval gate to make a metric
  prettier. If an enhancement conflicts with `docs/CONTENT_RULES.md`, the
  rules win and the enhancement doesn't ship.
- Verify against reality, not against your own report: a chunk file on
  disk, a ffprobe PASS, a platform receipt. The owner has been burned by
  "done" that wasn't — don't be that story.
- Keep the owner's report format: short, one decision at a time, links
  for anything published.
