#!/usr/bin/env python3
"""Verify a rendered clip before it enters the approval queue.

Checks (the pipeline's definition of 'done'):
  - video stream is 1080x1920, h264
  - audio sample rate is EXACTLY 48000 Hz (the loudnorm trap: without
    aresample=48000, TikTok/iOS play the clip silent)
  - duration within the expected window

Usage: python verify.py <clip.mp4> [--expect-seconds 60]
Exit code 0 = PASS, 1 = FAIL (reasons printed).
"""
import argparse, json, subprocess, sys

def probe(path):
    r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json",
                        "-show_streams", "-show_format", path],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError("ffprobe failed: " + r.stderr[:200])
    return json.loads(r.stdout)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("--expect-seconds", type=float, default=None)
    a = ap.parse_args()
    try:
        info = probe(a.clip)
    except Exception as e:
        print("FAIL:", e); return 1
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    fails = []
    if not v:
        fails.append("no video stream")
    else:
        if (v["width"], v["height"]) != (1080, 1920):
            fails.append(f"size is {v['width']}x{v['height']}, want 1080x1920")
        if v["codec_name"] != "h264":
            fails.append(f"video codec is {v['codec_name']}, want h264")
    if not au:
        fails.append("no audio stream")
    elif int(au["sample_rate"]) != 48000:
        fails.append(f"audio sample_rate is {au['sample_rate']}, want 48000 "
                     "(loudnorm trap - re-render with aresample=48000)")
    dur = float(info["format"]["duration"])
    if a.expect_seconds and abs(dur - a.expect_seconds) > 3:
        fails.append(f"duration {dur:.1f}s, expected ~{a.expect_seconds}s")
    if fails:
        print("FAIL", a.clip)
        for f in fails:
            print(" -", f)
        return 1
    print(f"PASS {a.clip} (1080x1920 h264, 48000 Hz, {dur:.1f}s)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
