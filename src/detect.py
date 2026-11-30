#!/usr/bin/env python3
"""Candidate detector for the Casa 3 clip pipeline.

Scores 60s windows from a faster-whisper transcript and applies Noel's
content rule (Nov 29, 2026): CLEAN ONLY - no woman-centered or explicit
content (his wife's rule). Anything flagged is rejected before it can
reach the approval queue. Human approval is still mandatory before posting.

Usage: python detect.py <transcript.json> [--top 8] [--window 60] [--step 30]
Output: queue/candidates.json + a printed ranked table.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))

HARD_BLOCK = [r"\bmami\b", r"\bculo\b", r"\bteta", r"\bsexo\b", r"desnud",
              r"perre", r"\bnalga", r"\bputa\b", r"\bcuerp[oa]\b.*\bde\b.*\bella\b"]
WOMAN_FOCUS = [r"\bmujer(es)?\b", r"\bella\b", r"\bla tipa\b", r"\bmorena\b",
               r"\brubia\b", r"\bhembra\b", r"\bchica\b"]

SEDUCTIVE = [r"qu\u00e9 rica", r"est\u00e1s buena", r"\bmamacita\b", r"\bpapacito\b",
             r"\brica\b.*\bmujer\b", r"te voy a dar\b", r"\bbesame\b", r"\bbeso\b.*\bella\b",
             r"\bligar\b", r"\bcoquet", r"\bsensual\b", r"\bsexy\b", r"qu\u00e9 buena est\u00e1",
             r"\bmi amor\b.*\bven\b", r"papacito", r"\bmami\b.*\bven\b"]

BOOST = {"fuego": 3, "policía": 3, "juicio": 3, "jaja": 4, "risa": 3,
         "miedo": 2, "atrac": 2, "grit": 2, "pelea": 3, "llor": 2, "abogado": 2,
         "culpable": 3, "inocente": 2, "mentira": 2, "verdad": 1}

def load_segments(path):
    d = json.load(open(path))
    if isinstance(d, dict) and "segments" in d:
        return d["segments"]
    return d

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--window", type=int, default=60)
    ap.add_argument("--step", type=int, default=30)
    a = ap.parse_args()
    segs = load_segments(a.transcript)
    if not segs:
        sys.exit("no segments in transcript")
    t_end = max(s["end"] for s in segs)
    rows = []
    t = 0.0
    while t + a.window <= t_end + 1:
        win = [s for s in segs if s["start"] >= t and s["start"] < t + a.window]
        text = " ".join(s["text"] for s in win).lower()
        hard = [p for p in HARD_BLOCK if re.search(p, text)]
        sed = [p for p in SEDUCTIVE if re.search(p, text)]
        if sed:
            hard = hard + ["seductive:" + p for p in sed]
        woman = [p for p in WOMAN_FOCUS if re.search(p, text)]
        # per-segment censor ranges: any segment matching a sensual/seductive
        # pattern is cut from the render (censored), even inside a kept window
        censor = [{"start": round(s["start"]), "end": round(s["end"]),
                   "text": s["text"][:80]}
                  for s in win
                  if any(re.search(p, s["text"].lower()) for p in HARD_BLOCK + SEDUCTIVE)]
        score = len(win) * 0.5
        for k, v in BOOST.items():
            score += text.count(k) * v
        status = "REJECTED" if hard or len(woman) >= 2 else ("REVIEW" if woman else "CLEAN")
        rows.append({"start": round(t), "end": round(t + a.window),
                     "score": round(score, 1), "status": status,
                     "hard_block": hard, "woman_flags": woman,
                     "censor_segments": censor,
                     "sample": " ".join(s["text"] for s in win)[:140]})
        t += a.step
    rows.sort(key=lambda r: -r["score"])
    out = os.path.join(HERE, "queue", "candidates.json")
    json.dump(rows[:50], open(out, "w"), indent=1, ensure_ascii=False)
    print(f"{'start':>6} {'score':>6}  status    sample")
    for r in rows[:a.top]:
        print(f"{r['start']:>6} {r['score']:>6}  {r['status']:<9} {r['sample'][:80]}")
    print("\nwrote", out)

if __name__ == "__main__":
    main()
