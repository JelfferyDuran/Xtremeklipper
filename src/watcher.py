#!/usr/bin/env python3
"""Casa 3 live watcher: rolling capture of the Alofoke Radio Show live stream.

Resolves the current live video from the channel /live URL (yt-dlp + cookies),
then records with ffmpeg in 10-minute segments. Keeps the last 12 hours.
Requires cookies.txt (one-time export from Noel's Brave) because YouTube
bot-walls datacenter IPs. Usage:
  python watcher.py [--cookies cookies.txt] [--segment 600] [--keep-hours 12]
"""
import argparse, os, shutil, subprocess, sys, time, glob

HERE = os.path.dirname(os.path.abspath(__file__))
YTDLP = os.environ.get("YTDLP") or shutil.which("yt-dlp") or "yt-dlp"
LIVE_URL = "https://www.youtube.com/@AlofokeRadioShow/live"

def resolve_stream(cookies):
    cmd = [YTDLP, "--no-warnings", "-f", "95/94/best", "-g", LIVE_URL]
    if cookies:
        cmd[1:1] = ["--cookies", cookies]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("resolve failed: " + r.stderr.strip()[:300])
    return r.stdout.strip().splitlines()[-1]

def prune(keep_hours):
    cutoff = time.time() - keep_hours * 3600
    for f in glob.glob(os.path.join(HERE, "chunks", "*.mp4")):
        if os.path.getmtime(f) < cutoff:
            os.remove(f)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cookies", default=os.path.join(HERE, "cookies.txt"))
    ap.add_argument("--segment", type=int, default=600)
    ap.add_argument("--keep-hours", type=float, default=12)
    a = ap.parse_args()
    cookies = a.cookies if os.path.exists(a.cookies) else None
    if not cookies:
        print("WARNING: no cookies.txt - YouTube will likely bot-wall the resolve.", flush=True)
    while True:
        try:
            url = resolve_stream(cookies)
            print("recording from resolved live URL", flush=True)
            out = os.path.join(HERE, "chunks", "chunk-%Y%m%d-%H%M%S.mp4")
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "warning",
                            "-i", url, "-c", "copy", "-f", "segment",
                            "-segment_time", str(a.segment), "-strftime", "1",
                            "-reset_timestamps", "1", out], check=False)
        except Exception as e:
            print("watcher error:", e, flush=True)
        prune(a.keep_hours)
        time.sleep(15)  # stream ended or dropped: re-resolve

if __name__ == "__main__":
    main()
