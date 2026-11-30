# 🚀 DISTRIBUTION — Per-Platform Field Guide

Everything below was learned by actually publishing (Nov 29, 2026), not
from documentation alone.

## Caption template (all platforms)

```
<HOOK — the funniest line or moment, Title Case, with 1–2 emojis>
Créditos: Alofoke Radio Show — en vivo 24/7 en su canal oficial.
#LaCasaDeAlofoke3 #Alofoke #SantiagoMatias #RepublicaDominicana
```

- TikTok adds `#fyp`; Instagram adds `#Reels`.
- `src/captions.py` generates these sidecar files per platform.

## Instagram — `@noelduran25`

- One MP4 via the connector's feed post = a **Reel**. Every video needs a
  JPEG **cover** (frame grab works).
- Media must live under the workspace; use `--retries 0` on writes and read
  the post back to confirm `visibility: public`.
- **Daily cap: 50 posts/day** per account (API-enforced). Stay far under it.
- Archiving via the connector was **disabled server-side** (Nov 29) — use
  the app/browser UI for takedowns until it returns.

## Facebook — personal profile (Jelffery Noel Durán)

- A single video post = a personal **Reel**. The receipt's `state` decides:
  - `published` (or no state) → done.
  - `processing` → read back with the returned `story_id`; the post exists
    with a public URL once processing lands.
- **An uncertain write must never be reposted** without a readback — that's
  how duplicates are born.
- The connector has **no delete** for personal posts; takedowns go through
  the UI (⋯ → Delete / Move to trash).

## TikTok — no connector (yet)

- Upload via the web upload page in a signed-in browser session.
- Settings: visibility Everyone, comments on, do **not** mark AI-generated
  (these are edited broadcast clips, not AI content).
- The pipeline stops at sign-in if no session exists and reports it — it
  never creates accounts or guesses credentials.

## X

- Same permission basis as TikTok/IG/FB. Post via the owner's signed-in
  session; keep captions under the limit by trimming the credit line last,
  never the hook.

## YouTube — ⛔ NOT a destination

Exclusive to the show's channel (see PLAYBOOK.md, Rights matrix). The only
YouTube lanes: (1) a **whitelist** granted by the media group, or
(2) a **transformative** reaction/commentary format owned by the creator.
Raw clips do not go to YouTube. Period.

## Verification discipline

A clip is "posted" only when the platform's own receipt or URL confirms it.
Report per platform, per clip, with links. "Processing", "accepted", and
"probably went through" are not published.
