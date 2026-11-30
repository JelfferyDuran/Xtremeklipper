#!/usr/bin/env python3
"""Own La Casa de Alofoke clipper — no paid APIs, no watermark.
Usage: python clipper.py <input.mp4> --out <dir> --clips 3 [--model small]
Pipeline: faster-whisper (es) -> score windows (audio RMS + transcript keywords)
-> top N non-overlapping 45-90s windows -> vertical 1080x1920 (blur-pad),
burned captions, loudnorm + aresample=48000 (loudnorm alone upsamples and
TikTok/iOS play silent — the aresample is mandatory).
"""
import argparse, json, math, os, re, subprocess, sys, time
from collections import Counter

KEYWORDS = {
    "atraco":3,"chaleco":3,"pelea":3,"discusión":3,"discusion":3,"juicio":3,
    "loco":2,"miedo":2,"robar":3,"atraca":3,"pistola":3,"matar":3,"golpe":2,
    "grita":2,"grito":2,"risa":1,"jaja":2,"mentira":2,"verdad":1,"policía":2,
    "policia":2,"ladrón":3,"ladron":3,"cárcel":2,"carcel":2,"dinero":1,
    "madre":1,"coño":2,"diablo":2,"maldita":2,"asesino":3,"víctima":2,"victima":2,
}

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"cmd failed: {' '.join(map(str,cmd))}\n{r.stderr[-2000:]}")
    return r

def srt_time(t):
    h=int(t//3600); m=int((t%3600)//60); s=int(t%60); ms=int((t-s-int((t%3600)//60)*60-int(t//3600)*3600)*1000) if False else int(round((t-math.floor(t))*1000))
    if ms==1000: s+=1; ms=0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def transcribe(inp, model_name, outdir):
    from faster_whisper import WhisperModel
    # Resume: reuse a complete saved transcript if present
    tj=os.path.join(outdir,"transcript.json")
    if os.path.exists(tj):
        try:
            prev=json.load(open(tj))
            if prev.get("segments") and prev["segments"][-1]["end"]>2000:
                print(f"Reusing saved transcript ({len(prev['segments'])} segments, model={prev.get('model')})", flush=True)
                return prev["segments"], prev.get("transcribe_seconds",0), prev.get("model",model_name)
        except Exception: pass
    t0=time.time()
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, info = model.transcribe(inp, language="es", beam_size=1, vad_filter=True,
                                      word_timestamps=False)
    segs=[]
    for s in segments:
        segs.append({"start":round(s.start,2),"end":round(s.end,2),"text":s.text.strip()})
        if len(segs)%100==0:
            # incremental save so a restart never loses everything
            with open(tj,"w") as f:
                json.dump({"model":model_name,"partial":True,"segments":segs}, f, ensure_ascii=False)
            print(f"  ...{len(segs)} segments, t={segs[-1]['end']:.0f}s", flush=True)
    elapsed=time.time()-t0
    with open(os.path.join(outdir,"transcript.json"),"w") as f:
        json.dump({"model":model_name,"language":info.language,"duration":info.duration,
                   "transcribe_seconds":round(elapsed,1),"segments":segs}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(outdir,"transcript.srt"),"w") as f:
        for i,s in enumerate(segs,1):
            f.write(f"{i}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{s['text']}\n\n")
    print(f"Transcribed {len(segs)} segments in {elapsed:.0f}s with model={model_name}", flush=True)
    return segs, elapsed, model_name

def audio_rms(inp, chunk=10):
    """RMS per chunk via ffmpeg astats, returns list of (start, rms_db)."""
    # Use ffmpeg volumedetect per chunk is slow; use astats with metadata print via ffmpeg -af astats + -f null parsing is complex.
    # Simpler robust route: extract per-chunk RMS using ffmpeg segment + volumedetect is also slow.
    # Use ffprobe/ffmpeg loudnorm-style: run ffmpeg astats over whole file with metadata interval.
    cmd=["ffmpeg","-i",inp,"-af",f"astats=metadata=1:reset={chunk*48000//1024}", "-f","null","-"]
    # fallback: silencedetect-free approach — parse RMS_level from astats summary per reset is unreliable in text log.
    # Practical approach used here: sample RMS with ffmpeg in chunk loop over a wav extracted once.
    return None

def extract_wav(inp, outdir):
    wav=os.path.join(outdir,"_audio.wav")
    if not os.path.exists(wav):
        run(["ffmpeg","-y","-v","error","-i",inp,"-vn","-ac","1","-ar","16000",wav])
    return wav

def rms_windows(wav, win=10):
    import wave, struct
    w=wave.open(wav); n=w.getnframes(); sr=w.getframerate()
    data=w.readframes(n); w.close()
    import array
    a=array.array('h'); a.frombytes(data)
    per=int(sr*win); out=[]
    for i in range(0, len(a)//per):
        chunk=a[i*per:(i+1)*per]
        if not chunk: break
        rms=math.sqrt(sum(x*x for x in chunk)/len(chunk))/32768.0
        db=20*math.log10(rms) if rms>0 else -80
        out.append((i*win, round(db,1)))
    return out

def score_windows(segs, rms, duration, win=60):
    # aggregate transcript per window
    scores=[]
    n=int(duration//win)
    # normalize rms to 0..1
    if rms:
        vals=[v for _,v in rms]; lo,hi=min(vals),max(vals); rng=(hi-lo) or 1
        rms_map={t:(v-lo)/rng for t,v in rms}
    else:
        rms_map={}
    for wi in range(n):
        ws=wi*win; we=ws+win
        text=" ".join(s["text"] for s in segs if ws <= s["start"] < we)
        low=text.lower()
        kw=sum(wt*low.count(k) for k,wt in KEYWORDS.items())
        excl=low.count("!")+text.count("¡")+text.count("!")
        caps=len(re.findall(r"\b[A-ZÁÉÍÓÚ]{3,}\b", text))
        words=len(text.split())
        rep=sum(c-1 for c in Counter(low.split()).values() if c>2)
        audio_avg=sum(rms_map.get(t,0) for t in range(ws,we,10))/max(1,len(range(ws,we,10)))
        score=kw*2.0 + excl*0.5 + caps*0.3 + min(rep,10)*0.4 + audio_avg*10.0 + min(words,120)/120*2.0
        scores.append({"start":ws,"end":we,"score":round(score,2),"kw":kw,"audio":round(audio_avg,2),"text_preview":text[:160]})
    scores.sort(key=lambda x:-x["score"])
    return scores

def pick_top(scores, k=3, min_gap=60):
    picked=[]
    for s in scores:
        if all(abs(s["start"]-p["start"])>=min_gap for p in picked):
            # extend/trim to 60-75s window already 60s — keep 60
            picked.append(s)
        if len(picked)>=k: break
    return sorted(picked, key=lambda x:x["start"])

def make_srt_slice(segs, start, end, path):
    items=[s for s in segs if s["end"]>start and s["start"]<end]
    with open(path,"w") as f:
        for i,s in enumerate(items,1):
            st=max(0,s["start"]-start); en=min(end-start, s["end"]-start)
            if en<=st: en=st+0.5
            f.write(f"{i}\n{srt_time(st)} --> {srt_time(en)}\n{s['text']}\n\n")
    return items

def title_for(items):
    text=" ".join(s["text"] for s in items)
    low=text.lower()
    hits=sorted(((low.count(k),k) for k in KEYWORDS), reverse=True)
    top=[k for c,k in hits if c>0][:2]
    # first strong line: longest early segment with a keyword or exclamation
    line=""
    for s in items[:6]:
        if any(k in s["text"].lower() for k in KEYWORDS) or "!" in s["text"]:
            line=s["text"].strip(); break
    if not line and items: line=items[0]["text"].strip()
    line=line[:70].strip()
    tag=" / ".join(top) if top else "momento viral"
    return f"{line} — La Casa de Alofoke 3 ({tag})"

def cut_clip(inp, start, dur, srt_path, out_path):
    # vertical blur-pad: split, bg scaled+blurred to 1080x1920, fg scaled to width 1080
    vf=(f"split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg];"
        f"[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
        f"subtitles={srt_path}:force_style='FontName=DejaVu Sans,FontSize=22,Bold=1,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,Outline=3,Alignment=2,MarginV=140'")
    run(["ffmpeg","-y","-v","error","-ss",str(start),"-i",inp,"-t",str(dur),
         "-vf",vf,"-af","loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000",
         "-c:v","libx264","-preset","veryfast","-crf","21","-c:a","aac","-b:a","128k", out_path])

def probe(path):
    r=run(["ffprobe","-v","error","-show_entries","stream=codec_name,width,height,sample_rate,codec_type","-show_entries","format=duration,size","-of","json",path])
    d=json.loads(r.stdout); v={}; a={}
    for s in d["streams"]:
        if s["codec_type"]=="video": v=s
        if s["codec_type"]=="audio": a=s
    return {"width":v.get("width"),"height":v.get("height"),"video_codec":v.get("codec_name"),
            "audio_codec":a.get("codec_name"),"sample_rate":int(a["sample_rate"]) if a.get("sample_rate") else None,
            "duration":round(float(d["format"]["duration"]),1),"size_bytes":int(d["format"]["size"])}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("--out",required=True); ap.add_argument("--clips",type=int,default=3)
    ap.add_argument("--model",default="small")
    args=ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    segs, elapsed, model_used = transcribe(args.input, args.model, args.out)
    wav=extract_wav(args.input, args.out)
    rms=rms_windows(wav)
    dur=segs[-1]["end"] if segs else 0
    scores=score_windows(segs, rms, dur)
    print("Top windows:", json.dumps(scores[:8], ensure_ascii=False, indent=1), flush=True)
    picked=pick_top(scores, args.clips)
    manifest=[]
    for i,p in enumerate(picked,1):
        start=p["start"]; length=60
        srt_path=os.path.join(args.out, f"_clip{i}.srt")
        items=make_srt_slice(segs, start, start+length, srt_path)
        title=title_for(items)
        out_path=os.path.join(args.out, f"clip-{i}.mp4")
        # subtitles filter needs escaped path
        srt_esc=srt_path.replace(":","\\:").replace("'","\\'")
        cut_clip(args.input, start, length, srt_esc, out_path)
        info=probe(out_path)
        manifest.append({"file":f"clip-{i}.mp4","title":title,"start":start,"end":start+length,
                         "score":p["score"],"score_detail":{"kw":p["kw"],"audio_norm":p["audio"]},
                         **info})
        print(f"clip-{i}: {title} [{start}-{start+length}] score={p['score']} -> {info}", flush=True)
        os.remove(srt_path)
    if os.path.exists(wav): os.remove(wav)
    with open(os.path.join(args.out,"manifest.json"),"w") as f:
        json.dump({"source":os.path.abspath(args.input),"model":model_used,
                   "transcribe_seconds":round(elapsed,1),"clips":manifest}, f, ensure_ascii=False, indent=2)
    print("DONE", flush=True)

if __name__=="__main__":
    main()
