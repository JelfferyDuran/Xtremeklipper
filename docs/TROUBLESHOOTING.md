# 🔧 TROUBLESHOOTING

## YouTube resolve fails: "Sign in to confirm you're not a bot"

Datacenter IPs are bot-walled by YouTube. Fix: one-time `cookies.txt`
export from the owner's logged-in browser (extension: "Get cookies.txt
LOCALLY" → youtube.com → export), then `watcher.py --cookies cookies.txt`.
Running the watcher on the owner's own machine (residential IP + local
browser session, e.g. `--cookies-from-browser brave` with yt-dlp directly)
avoids the wall entirely — the recommended deployment.

## Clip plays silent on TikTok / iPhone

The loudnorm trap: `loudnorm` upsamples to 96/192 kHz and iOS/TikTok mute
the file. Chain `aresample=48000` after loudnorm and verify with
`src/verify.py` (checks `sample_rate == 48000`) before approving any clip.

## faster-whisper crashes or decodes garbage

Check the PyAV pin: `av==12.3.0`. Newer PyAV breaks decoding. Reinstall:
`pip install av==12.3.0`.

## Face zooms look soft

Expected on wide shots (faces are 20–45 px at 720p). Prefer close-camera
moments and cap zoom by face size. See PLAYBOOK.md.

## Publish approval expired / timed out

The action **did not happen**. Do not retry silently; tell the owner it
needs a fresh approval and wait for their tap.

## A publish returned an uncertain state

Read the post back (connector read / story_id / profile check) before any
retry. Duplicates are worse than delays.

## Watcher records nothing / empty chunks

1. Is the show actually live? Resolve the `/live` URL and check for a
   current live video ID.
2. Did the resolved HLS URL expire? The watcher re-resolves on every loop;
   check `logs/` for resolve errors.
3. Disk full? 12 h of chunks ≈ 25–32 GB at 720p.

## Instagram archive returns 403 `query_not_allowed`

Known server-side disable (Nov 29, 2026). Use the app/browser UI for
takedowns and re-check the connector later; reconnecting does not help.
