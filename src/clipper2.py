#!/usr/bin/env python3
"""Clipper V2 — comedy/drama edit style for La Casa de Alofoke clips.
Adds over V1: LOW captions (ASS, lower third, keyword words in yellow) + hook
title top for first 3s, FILLED vertical frame (scale-to-fill + crop, no blur
bars) with slow PAN, JUMP CUTS (silences >0.5s removed), punch-in ZOOM at the
2 highest-energy moments (smooth 0.4s ramp via zoompan), SLOW-MO 0.5x on the
most dramatic line, FAST 1.6x on one filler stretch. Audio stays in sync
(setpts + atempo per segment, concat, then loudnorm + aresample=48000 —
loudnorm alone upsamples and TikTok/iOS go silent, aresample is mandatory).

Usage:
  ~/workspace/.stt-venv/bin/python clipper2.py <short_source.mp4> \
      --transcript <transcript.json> --src-offset 1080 --out <outdir>
--src-offset: seconds where the short source starts in the transcript's
timeline (0 if the transcript was made from the short source itself).
"""
import argparse, json, math, os, re, subprocess, sys, wave, array

KEYWORDS = {
    "atraco":3,"chaleco":3,"pelea":3,"discusión":3,"discusion":3,"juicio":3,
    "loco":2,"miedo":2,"robar":3,"atraca":3,"pistola":3,"matar":3,"golpe":2,
    "grita":2,"grito":2,"risa":1,"jaja":2,"mentira":2,"verdad":1,"policía":2,
    "policia":2,"ladrón":3,"ladron":3,"cárcel":2,"carcel":2,"dinero":1,
    "madre":1,"coño":2,"diablo":2,"maldita":2,"asesino":3,"víctima":2,"victima":2,
    "súbete":2,"subete":2,"pepazos":3,"manejar":1,"chofer":2,
}
FPS = 30

def run(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"cmd failed: {' '.join(map(str,cmd))}\n{r.stderr[-2500:]}")
    return r

def probe(path):
    r = run(["ffprobe","-v","error","-show_entries","stream=codec_name,width,height,sample_rate,codec_type",
             "-show_entries","format=duration,size","-of","json",path])
    d = json.loads(r.stdout); v = {}; a = {}
    for s in d["streams"]:
        if s["codec_type"]=="video": v = s
        if s["codec_type"]=="audio": a = s
    return {"width":v.get("width"),"height":v.get("height"),"video_codec":v.get("codec_name"),
            "audio_codec":a.get("codec_name"),
            "sample_rate":int(a["sample_rate"]) if a.get("sample_rate") else None,
            "duration":round(float(d["format"]["duration"]),2),"size_bytes":int(d["format"]["size"])}

def media_duration(path):
    r = run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",path])
    return float(r.stdout.strip())

# ---------- analysis ----------
def rms_per_halfsec(inp, workdir):
    wav = os.path.join(workdir,"_a.wav")
    run(["ffmpeg","-y","-v","error","-i",inp,"-vn","-ac","1","-ar","16000",wav])
    w = wave.open(wav); n = w.getnframes(); sr = w.getframerate()
    data = w.readframes(n); w.close()
    a = array.array('h'); a.frombytes(data)
    step = sr//2; out = []
    for i in range(0, len(a)//step):
        ch = a[i*step:(i+1)*step]
        rms = math.sqrt(sum(x*x for x in ch)/len(ch))/32768.0
        out.append((i*0.5, round(rms,4)))
    return out

def detect_silences(inp, min_dur=0.5, noise="-35dB"):
    r = run(["ffmpeg","-v","info","-i",inp,"-af",f"silencedetect=noise={noise}:d={min_dur}","-f","null","-"], check=False)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends   = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(starts, ends[:len(starts)]))

def kw_score(text):
    low = text.lower()
    return sum(w*low.count(k) for k,w in KEYWORDS.items()) + text.count("!") + text.count("¡")

def pick_window(segs, rms, dur, win=60):
    """Sliding 60s window, step 5s: keyword hits + audio energy."""
    rms_map = {t:v for t,v in rms}
    best = None
    t = 0.0
    while t + win <= dur + 0.01:
        text = " ".join(s["text"] for s in segs if t <= s["start"] < t+win)
        kw = kw_score(text)
        energy = sum(rms_map.get(round(x*2)/2,0) for x in [t+i*0.5 for i in range(int(win*2))])
        score = kw*2.0 + energy*8.0
        if best is None or score > best["score"]:
            best = {"start":round(t,1),"end":round(t+win,1),"score":round(score,2),"kw":kw}
        t += 5.0
    return best

# ---------- timeline building ----------
def build_timeline(segs, rms, win_start, win_end, silences):
    """Returns sub-segments [{src_start,src_end,speed,zoom}] in source time,
    plus effect metadata. Silences inside the window are removed."""
    # keep intervals = window minus silences (keep 0.08s of pad at edges)
    keeps = []
    cur = win_start
    removed = []
    for ss,se in silences:
        ss2, se2 = max(ss,win_start), min(se,win_end)
        if se2 <= win_start or ss2 >= win_end: continue
        if ss2 > cur: keeps.append((cur, ss2))
        removed.append({"src_start":round(ss2,2),"src_end":round(se2,2),"seconds":round(se2-ss2,2)})
        cur = max(cur, se2)
    if cur < win_end: keeps.append((cur, win_end))
    keeps = [(a,b) for a,b in keeps if b-a > 0.25]

    # --- choose effects (source time) ---
    inwin = [s for s in segs if s["end"]>win_start and s["start"]<win_end]
    # slow-mo: highest keyword/excitement transcript line, 1-4s long
    slow_candidates = [s for s in inwin if 0.8 <= (s["end"]-s["start"]) <= 4.5]
    slow = max(slow_candidates, key=lambda s: kw_score(s["text"])) if slow_candidates else None
    slow_range = (max(slow["start"],win_start), min(slow["end"],win_end)) if slow else None
    # fast: lowest-score transcript stretch >=2.5s with zero keywords, not overlapping slow
    fast_candidates = [s for s in inwin if (s["end"]-s["start"])>=2.5 and kw_score(s["text"])==0
                       and not (slow_range and s["start"]<slow_range[1] and s["end"]>slow_range[0])]
    fast = min(fast_candidates, key=lambda s: kw_score(s["text"])) if fast_candidates else None
    if fast is None:  # fallback: any >=2.5s line not overlapping slow-mo
        fc = [s for s in inwin if (s["end"]-s["start"])>=2.5 and not (slow_range and s["start"]<slow_range[1] and s["end"]>slow_range[0])]
        fast = fc[len(fc)//2] if fc else None
    fast_range = (max(fast["start"],win_start), min(fast["end"],win_end)) if fast else None
    # zooms: top-2 audio RMS peaks (0.5s bins) inside window, >=8s apart, not in slow range
    cand = sorted([(v,t) for t,v in rms if win_start <= t < win_end], reverse=True)
    zooms = []
    for v,t in cand:
        zs, ze = t, t+1.8
        if slow_range and zs < slow_range[1] and ze > slow_range[0]: continue
        if any(abs(zs - z[0]) < 8 for z in zooms): continue
        zooms.append((round(zs,2), round(ze,2), v))
        if len(zooms) >= 2: break
    zooms.sort()

    # split keeps at every effect boundary
    bounds = set()
    for r in [slow_range, fast_range] + [(z[0],z[1]) for z in zooms]:
        if r: bounds.add(round(r[0],3)); bounds.add(round(r[1],3))
    subs = []
    for a,b in keeps:
        pts = sorted([a] + [x for x in bounds if a < x < b] + [b])
        for x,y in zip(pts, pts[1:]):
            if y-x < 0.2: continue
            mid = (x+y)/2
            speed = 1.0; zoom = False
            if slow_range and slow_range[0]-0.01 <= mid <= slow_range[1]+0.01: speed = 0.5
            elif fast_range and fast_range[0]-0.01 <= mid <= fast_range[1]+0.01: speed = 1.6
            if any(z[0]-0.01 <= mid <= z[1]+0.01 for z in zooms): zoom = True
            subs.append({"src_start":round(x,3),"src_end":round(y,3),"speed":speed,"zoom":zoom})
    # output-time mapping
    t_out = 0.0
    for s in subs:
        s["out_start"] = round(t_out,3)
        s["out_dur"] = (s["src_end"]-s["src_start"])/s["speed"]
        t_out += s["out_dur"]
        s["out_end"] = round(t_out,3)
    meta = {"removed_silences":removed,
            "seconds_removed":round(sum(r["seconds"] for r in removed),2),
            "slow_mo_src": {"start":slow_range[0],"end":slow_range[1],"text":slow["text"],"speed":0.5} if slow else None,
            "fast_src": {"start":fast_range[0],"end":fast_range[1],"text":fast["text"],"speed":1.6} if fast else None,
            "zooms_src":[{"start":z[0],"end":z[1],"rms":z[2]} for z in zooms]}
    return subs, meta, t_out

def src_to_out(subs, t):
    for s in subs:
        if s["src_start"]-0.01 <= t <= s["src_end"]+0.01:
            return s["out_start"] + (t - s["src_start"])/s["speed"]
    return None

# ---------- ASS captions ----------
def ass_time(t):
    h=int(t//3600); m=int((t%3600)//60); s=t-h*3600-m*60
    return f"{h}:{m:02d}:{s:05.2f}"

def style_words(text):
    out = []
    for w in text.split():
        clean = re.sub(r"[^\wáéíóúñü]","",w.lower())
        if clean in KEYWORDS:
            out.append("{\\c&H00FFFF&}"+w+"{\\c&HFFFFFF&}")
        else:
            out.append(w)
    return " ".join(out)

def build_ass(segs, subs, win_start, win_end, hook_text, path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,64,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,4,1,2,60,60,210,1
Style: Hook,DejaVu Sans,76,&H0000FFFF,&H0000FFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,1,8,50,50,130,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    hook = hook_text.replace("\n"," ")[:60].upper()
    lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(3.0)},Hook,,0,0,0,,{hook}")
    for s in segs:
        if s["end"] <= win_start or s["start"] >= win_end: continue
        # split the transcript segment across sub-segments (silence/speed aware)
        a, b = max(s["start"],win_start), min(s["end"],win_end)
        oa, ob = src_to_out(subs,a), src_to_out(subs,b)
        if oa is None or ob is None or ob-oa < 0.25: continue
        lines.append(f"Dialogue: 0,{ass_time(oa)},{ass_time(ob)},Cap,,0,0,0,,{style_words(s['text'])}")
    with open(path,"w") as f: f.write("\n".join(lines)+"\n")

# ---------- rendering ----------
def render_segment(inp, seg, frame_offset, out_path):
    dur_src = seg["src_end"]-seg["src_start"]
    speed = seg["speed"]
    # video: fill 1080x1920. Source 1280x720 -> scale by height (1920) = 3413 wide.
    if seg["zoom"]:
        # zoompan smooth punch-in: ramp to 1.35x over 12 frames (0.4s), hold, on filled frame
        vf = (f"scale=3414:1920,crop=1080:1920:x='(in_w-1080)/2':y=0,"
              f"zoompan=z='1+0.35*min(on/12\\,1)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d=100000:fps={FPS}:s=1080x1920,"
              f"trim=duration={dur_src/speed:.3f},setpts=PTS-STARTPTS")
        # note: zoompan consumes frames; feed it the sped/slowed stream first
        vf = (f"setpts=(PTS-STARTPTS)/{speed},fps={FPS},scale=3414:1920,"
              f"crop=1080:1920:x='(in_w-1080)/2':y=0,"
              f"zoompan=z='1+0.35*min(on/12\\,1)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d=1:fps={FPS}:s=1080x1920,trim=duration={dur_src/speed:.3f},setpts=PTS-STARTPTS")
    else:
        # slow PAN: crop x drifts ~0.9px/frame across the whole clip (frame_offset carries continuity)
        vf = (f"setpts=(PTS-STARTPTS)/{speed},fps={FPS},scale=3414:1920,"
              f"crop=1080:1920:x='min(max((in_w-1080)/2-650+(n+{frame_offset})*0.9\\,0)\\,in_w-1080)':y=0,"
              f"trim=duration={dur_src/speed:.3f},setpts=PTS-STARTPTS")
    af = f"atempo={speed}" if speed != 1.0 else "anull"
    run(["ffmpeg","-y","-v","error","-ss",f"{seg['src_start']:.3f}","-i",inp,"-t",f"{dur_src:.3f}",
         "-vf",vf,"-af",af,"-c:v","libx264","-preset","veryfast","-crf","20",
         "-c:a","aac","-b:a","128k","-ar","48000",out_path])
    return int(round(dur_src/speed*FPS))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--src-offset", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--window", type=float, default=None, help="force window start (source-local seconds)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    work = os.path.join(args.out,"_work"); os.makedirs(work, exist_ok=True)

    tj = json.load(open(args.transcript))
    segs_all = tj["segments"]
    dur = media_duration(args.input)
    # transcript segments local to the short source
    segs = []
    for s in segs_all:
        ls, le = s["start"]-args.src_offset, s["end"]-args.src_offset
        if le > 0 and ls < dur:
            segs.append({"start":round(max(ls,0.0),2),"end":round(le,2),"text":s["text"]})

    rms = rms_per_halfsec(args.input, work)
    win = {"start":args.window,"end":args.window+60} if args.window is not None else pick_window(segs, rms, dur)
    ws, we = win["start"], win["end"]
    print(f"WINDOW {ws}-{we} score={win.get('score')}", flush=True)

    sil = detect_silences(args.input)
    print(f"SILENCES>0.5s in window: {[x for x in sil if x[1]>ws and x[0]<we]}", flush=True)
    subs, meta, total_out = build_timeline(segs, rms, ws, we, sil)
    print("EFFECTS:", json.dumps(meta, ensure_ascii=False), flush=True)
    print(f"SUBSEGMENTS: {len(subs)}  planned out duration: {total_out:.1f}s", flush=True)

    # hook = strongest line in window
    inwin = [s for s in segs if s["end"]>ws and s["start"]<we]
    hook_seg = max(inwin, key=lambda s: kw_score(s["text"])) if inwin else {"text":"LA CASA DE ALOFOKE 3"}
    ass_path = os.path.join(work,"caps.ass")
    build_ass(segs, subs, ws, we, hook_seg["text"], ass_path)

    # render sub-segments and concat
    parts = []
    frame_off = 0
    for i,sg in enumerate(subs):
        p = os.path.join(work, f"part{i:02d}.mp4")
        frame_off += render_segment(args.input, sg, frame_off, p)
        parts.append(p)
        print(f"  part{i:02d} src {sg['src_start']}-{sg['src_end']} speed={sg['speed']} zoom={sg['zoom']} -> out {sg['out_start']:.1f}-{sg['out_end']:.1f}", flush=True)
    concat_list = os.path.join(work,"list.txt")
    with open(concat_list,"w") as f:
        for p in parts: f.write(f"file '{p}'\n")
    joined = os.path.join(work,"joined.mp4")
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",concat_list,
         "-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","128k",joined])

    out_path = os.path.join(args.out,"v2-clip.mp4")
    ass_esc = ass_path.replace("\\","/").replace(":","\\:").replace("'","\\'")
    run(["ffmpeg","-y","-v","error","-i",joined,"-vf",f"ass={ass_esc}",
         "-af","loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000",
         "-c:v","libx264","-preset","veryfast","-crf","21","-c:a","aac","-b:a","160k",out_path])
    info = probe(out_path)

    # translate effects to OUTPUT timestamps for the manifest
    def to_out(rng):
        if not rng: return None
        a = src_to_out(subs, rng["start"]); b = src_to_out(subs, rng["end"])
        return {"out_start":round(a,2) if a is not None else None,
                "out_end":round(b,2) if b is not None else None, **rng}
    manifest = {
        "source": os.path.abspath(args.input), "src_offset_in_original": args.src_offset,
        "window_in_source": {"start":ws,"end":we,"score":win.get("score")},
        "hook_title": hook_seg["text"],
        "jump_cuts": {"count": len(meta["removed_silences"]), "seconds_removed": meta["seconds_removed"],
                      "removed": meta["removed_silences"]},
        "zooms": [ {**z, "out_start": round(src_to_out(subs,z["start"]),2), "out_end": round(src_to_out(subs,z["end"]),2)} for z in meta["zooms_src"] ],
        "slow_mo": to_out(meta["slow_mo_src"]), "fast": to_out(meta["fast_src"]),
        "subsegments": subs,
        "output": {"file":"v2-clip.mp4", **info},
    }
    with open(os.path.join(args.out,"manifest.json"),"w") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("FINAL:", json.dumps(info), flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
