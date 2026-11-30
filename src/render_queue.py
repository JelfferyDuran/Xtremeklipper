#!/usr/bin/env python3
"""Glue between detection and editing: build clean render sources.

For each candidate in candidates.json:
  - CLEAN  -> cut the window from the source video into queue/
  - REVIEW -> only with --include-review; censor_segments are CUT OUT
              (the remaining pieces are concatenated, in order)
  - REJECTED -> never touched

The output files are editor-ready sources for clipper3.py, plus a
queue/manifest.json describing each one (window, status, cuts made).

Usage:
  python render_queue.py --source chunks/chunk-20261129-190000.mp4 \
      --candidates queue/candidates.json [--include-review] [--limit 5]
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))

def keep_ranges(start, end, cuts):
    cuts = sorted((max(start, c["start"]), min(end, c["end"])) for c in cuts)
    ranges, cur = [], start
    for cs, ce in cuts:
        if cs > cur:
            ranges.append((cur, cs))
        cur = max(cur, ce)
    if cur < end:
        ranges.append((cur, end))
    return [(a, b) for a, b in ranges if b - a >= 1.0]

def cut_concat(src, ranges, out):
    if len(ranges) == 1:
        a, b = ranges[0]
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
               "-ss", str(a), "-to", str(b), "-i", src, "-c", "copy", out]
        return subprocess.run(cmd).returncode == 0
    parts = []
    for i, (a, b) in enumerate(ranges):
        p = out + f".part{i}.mp4"
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                            "-ss", str(a), "-to", str(b), "-i", src,
                            "-c", "copy", p])
        if r.returncode != 0:
            return False
        parts.append(p)
    lst = out + ".list.txt"
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    ok = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                         "-f", "concat", "-safe", "0", "-i", lst,
                         "-c", "copy", out]).returncode == 0
    for p in parts:
        os.remove(p)
    os.remove(lst)
    return ok

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--include-review", action="store_true")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out-dir", default=os.path.join(HERE, "..", "queue"))
    a = ap.parse_args()
    rows = json.load(open(a.candidates))
    os.makedirs(a.out_dir, exist_ok=True)
    manifest, made = [], 0
    for r in rows:
        if made >= a.limit:
            break
        if r["status"] == "REJECTED":
            continue
        if r["status"] == "REVIEW" and not a.include_review:
            continue
        ranges = keep_ranges(r["start"], r["end"], r.get("censor_segments", []))
        if not ranges:
            continue
        name = f"candidate-{r['start']}.mp4"
        out = os.path.join(a.out_dir, name)
        if cut_concat(a.source, ranges, out):
            manifest.append({"file": name, "start": r["start"], "end": r["end"],
                             "status": r["status"], "score": r["score"],
                             "kept_ranges": ranges,
                             "cuts": len(r.get("censor_segments", [])),
                             "sample": r["sample"][:100]})
            made += 1
            print("queued", name, r["status"], "cuts:", len(r.get("censor_segments", [])))
    json.dump(manifest, open(os.path.join(a.out_dir, "manifest.json"), "w"),
              indent=1, ensure_ascii=False)
    print(f"{made} render source(s) in {a.out_dir}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
