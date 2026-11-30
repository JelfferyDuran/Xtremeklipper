#!/usr/bin/env python3
"""Generate per-platform caption sidecars for a rendered clip.

Reads a candidate row (from detect.py output) and writes caption files:
  <clip>.caption.instagram.txt / .facebook.txt / .tiktok.txt / .x.txt

Every caption credits the source show. The hook is built from the
candidate's funniest sample line; override with --hook.

Usage: python captions.py --candidate-start 1620 --clip queue/chunk-...-1620.mp4
       python captions.py --hook "El juicio a Chucky 30" --clip clip.mp4
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CREDIT = "Créditos: Alofoke Radio Show — en vivo 24/7 en su canal oficial."
TAGS = {
    "instagram": "#LaCasaDeAlofoke3 #Alofoke #SantiagoMatias #RepublicaDominicana #Reels",
    "facebook":  "#LaCasaDeAlofoke3 #Alofoke #SantiagoMatias #RepublicaDominicana",
    "tiktok":    "#LaCasaDeAlofoke3 #Alofoke #SantiagoMatias #RepublicaDominicana #fyp",
    "x":         "#LaCasaDeAlofoke3 #Alofoke",
}

def hook_from_sample(sample):
    # first punchy sentence of the transcript sample, title-cased lightly
    s = re.split(r"[.!?]", sample.strip())[0].strip()
    return (s[:70] + "…") if len(s) > 70 else s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True)
    ap.add_argument("--hook", default=None)
    ap.add_argument("--candidates", default=os.path.join(HERE, "..", "queue", "candidates.json"))
    ap.add_argument("--candidate-start", type=int, default=None)
    a = ap.parse_args()
    hook = a.hook
    if hook is None and a.candidate_start is not None:
        rows = json.load(open(a.candidates))
        row = next((r for r in rows if r["start"] == a.candidate_start), None)
        if row is None:
            sys.exit("candidate not found")
        if row["status"] == "REJECTED":
            sys.exit("candidate is REJECTED - no captions for banned content")
        hook = hook_from_sample(row["sample"])
    if not hook:
        sys.exit("no hook: pass --hook or --candidate-start")
    base = os.path.splitext(a.clip)[0]
    for platform, tags in TAGS.items():
        text = f"{hook}\n{CREDIT}\n{tags}"
        if platform == "x":
            text = f"{hook}\nCréditos: Alofoke Radio Show. {tags}"
        path = f"{base}.caption.{platform}.txt"
        open(path, "w", encoding="utf-8").write(text + "\n")
        print("wrote", path)
    return 0

if __name__ == "__main__":
    sys.exit(main())
