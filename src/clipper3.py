#!/usr/bin/env python3
"""Clipper V3 — FACE SNAP-ZOOMS for La Casa de Alofoke clips.

Noel's correction over V2: not a smooth scene zoom — SNAP zooms IN to the
FACE / gestures, fast in (~5 frames), HOLD on the reaction, fast OUT.
TikTok comedy/meme style, to make it eye-catching.

Keeps from V2: same window (apples-to-apples), LOW captions with yellow
keyword highlights + top hook (first 3s), FILLED vertical frame (no blur
bars), jump cuts (silences >0.5s removed), loudnorm + aresample=48000
(mandatory — loudnorm alone upsamples and TikTok/iOS go silent).

How it works:
  1. YuNet face detection (OpenCV Zoo model, models/face_detection_yunet_2023mar.onnx)
     sampled every 0.25s over the window; Haar cascade is the fallback.
  2. Zoom moments are picked from V2's signals (audio RMS peaks +
     exclamatory transcript lines). Per moment, a face cluster is chosen
     (largest face in the main-group area, tracked by nearest centre,
     EMA-smoothed so the crop doesn't jitter). One moment is the GESTURE
     zoom: the raised-arm "¡Súbete allá la policía!" scene — her face is
     turned away (back of head to camera), so that zoom centres on a
     fixed face+arm+upper-body region verified on the actual frame.
  3. Frames are rendered per-frame with OpenCV: crop window with animated
     scale (snap in 5f / hold / snap out 5f) and centre, gentle pan in
     wide shots, resized to 1080x1920, piped to libx264.
  4. Audio: same jump-cut timeline via atrim/concat, loudnorm+aresample.
     Captions burned last (ASS, same styles as V2).

Faces in this footage are SMALL (20-45px wide — wide group shot), so the
zoom factor is adaptive: it targets ~300px face width on the 1080-wide
output, clamped to 2.2x-3.6x vs the base vertical crop. A flat 2x zoom
would not even read as a face zoom on faces this size.

Usage:
  ~/workspace/.stt-venv/bin/python clipper3.py <short_source.mp4> \
      --transcript <transcript.json> --src-offset 1080 --out <outdir> [--window 0]
"""
import argparse, json, math, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import cv2
import clipper2 as c2  # reuse: run, probe, rms, silences, KEYWORDS, ASS helpers

FPS = 30
OUT_W, OUT_H = 1080, 1920
BASE_CROP_W, BASE_CROP_H = 405.0, 720.0   # 9:16 fill crop of the 1280x720 source
SNAP_FRAMES = 5                            # ~0.17s at 30fps — a snap, not a ramp
HERE = os.path.dirname(os.path.abspath(__file__))
YUNET = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")

# ---------------- face detection ----------------
def make_detector(w, h):
    if os.path.exists(YUNET):
        try:
            det = cv2.FaceDetectorYN.create(YUNET, "", (w, h), 0.7, 0.3, 5000)
            return ("yunet", det)
        except Exception as e:
            print(f"YuNet failed to load ({e}); falling back to Haar", flush=True)
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return ("haar", cascade)

def detect_faces(det_pair, frame):
    kind, det = det_pair
    out = []
    if kind == "yunet":
        _, faces = det.detect(frame)
        if faces is not None:
            for f in faces:
                out.append({"x": float(f[0]), "y": float(f[1]), "w": float(f[2]),
                            "h": float(f[3]), "conf": float(f[14])})
    else:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        for (x, y, w, h) in det.detectMultiScale(gray, 1.1, 5, minSize=(15, 15)):
            out.append({"x": float(x), "y": float(y), "w": float(w), "h": float(h), "conf": 1.0})
    for f in out:
        f["cx"] = f["x"] + f["w"] / 2; f["cy"] = f["y"] + f["h"] / 2
    return out

def sample_faces(inp, t0, t1, step=0.25):
    cap = cv2.VideoCapture(inp)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    det_pair = make_detector(w, h)
    samples = {}
    t = t0
    while t <= t1 + 1e-6:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok: break
        samples[round(t, 2)] = detect_faces(det_pair, frame)
        t += step
    cap.release()
    return det_pair[0], samples

def pick_face_track(samples, t_start, t_end):
    """Choose the main face near t_start (largest in the main-group area),
    track it across [t_start, t_end] by nearest centre, EMA-smooth.
    Returns list of (t, cx, cy, w, h) or None."""
    times = sorted(samples)
    near = [t for t in times if t_start - 0.5 <= t <= t_start + 0.5]
    if not near: return None
    seed = None
    for t in near:
        for f in samples[t]:
            if 300 <= f["cx"] <= 1000 and f["w"] >= 18:
                if seed is None or f["w"] * f["h"] > seed["w"] * seed["h"]:
                    seed = f
    if seed is None: return None
    track = []
    cx, cy, fw, fh = seed["cx"], seed["cy"], seed["w"], seed["h"]
    for t in times:
        if t < t_start - 0.75 or t > t_end + 0.25: continue
        cands = samples[t]
        if cands:
            best = min(cands, key=lambda f: (f["cx"] - cx) ** 2 + (f["cy"] - cy) ** 2)
            if (best["cx"] - cx) ** 2 + (best["cy"] - cy) ** 2 < 90 ** 2:
                cx = 0.35 * best["cx"] + 0.65 * cx; cy = 0.35 * best["cy"] + 0.65 * cy
                fw = 0.35 * best["w"] + 0.65 * fw; fh = 0.35 * best["h"] + 0.65 * fh
        track.append((t, cx, cy, fw, fh))
    return track

def track_at(track, t):
    if not track: return None
    if t <= track[0][0]: return track[0][1:]
    if t >= track[-1][0]: return track[-1][1:]
    for (t0, *a), (t1, *b) in zip(track, track[1:]):
        if t0 <= t <= t1:
            k = (t - t0) / max(t1 - t0, 1e-6)
            return tuple(x + (y - x) * k for x, y in zip(a, b))
    return track[-1][1:]

# ---------------- zoom planning ----------------
def plan_zooms(samples, rms):
    """Moments from V2's proven signals on this window (source-local time):
       Z1 RMS peak ~15.5 (line '¡Ella va a ser la que va a querer atrascar!')
       Z2 GESTURE ~35.0 ('¡Súbete allá la policía!' — raised arm, face away)
       Z3 RMS peak ~53.5 (loudest moment of the window)
       Gesture region centre verified on the extracted frame f_35.0.jpg:
       raised fist ~(730,200), back of head ~(655,415) -> region (690,320)."""
    zooms = []
    for name, t_in, hold_end, kind in [
            ("Z1_face_rms_peak", 15.6, 17.3, "face"),
            ("Z2_gesture_raised_arm", 34.6, 36.1, "gesture"),
            ("Z3_face_rms_peak", 53.6, 55.0, "face")]:
        z = {"name": name, "kind": kind, "src_in_start": t_in,
             "src_in_end": round(t_in + SNAP_FRAMES / FPS, 3),
             "src_hold_end": hold_end,
             "src_out_end": round(hold_end + SNAP_FRAMES / FPS, 3)}
        if kind == "gesture":
            z.update({"center": [690.0, 320.0], "zoom_factor": 2.1,
                      "target": "gesture region: raised arm + head/upper body of the woman "
                                "facing away from camera (no usable face — back of head)"})
        else:
            track = pick_face_track(samples, t_in, hold_end)
            if not track:
                print(f"WARNING: no face track for {name}", flush=True); continue
            cx, cy, fw, fh = track_at(track, t_in + 0.4)
            zf = min(3.6, max(2.2, 120.0 / max(fw, 15.0)))  # target ~320px face on 1080 out
            z.update({"track": track, "zoom_factor": round(zf, 2),
                      "seed_face_box": {"cx": round(cx, 1), "cy": round(cy, 1),
                                        "w": round(fw, 1), "h": round(fh, 1)},
                      "target": "face (largest YuNet face in main-group area at the RMS peak, tracked + EMA-smoothed)"})
        zooms.append(z)
    return zooms

def zoom_state(zooms, t_src):
    """Returns (scale, cx, cy) for a source time: snap in 5f, hold, snap out 5f."""
    for z in zooms:
        if z["src_in_start"] <= t_src <= z["src_out_end"]:
            if t_src < z["src_in_end"]:
                p = (t_src - z["src_in_start"]) / (z["src_in_end"] - z["src_in_start"])
            elif t_src <= z["src_hold_end"]:
                p = 1.0
            else:
                p = 1.0 - (t_src - z["src_hold_end"]) / (z["src_out_end"] - z["src_hold_end"])
            if z["kind"] == "gesture":
                tcx, tcy = z["center"]
            else:
                tcx, tcy, _, _ = track_at(z["track"], t_src)
            return p, z["zoom_factor"], tcx, tcy, z
    return 0.0, 1.0, None, None, None

# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--src-offset", type=float, default=1080.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--window", type=float, default=0.0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    work = os.path.join(args.out, "_work"); os.makedirs(work, exist_ok=True)
    ws, we = args.window, args.window + 60.0

    tj = json.load(open(args.transcript))
    segs = []
    for s in tj["segments"]:
        ls, le = s["start"] - args.src_offset, s["end"] - args.src_offset
        if le > ws and ls < we:
            segs.append({"start": round(max(ls, ws), 2), "end": round(min(le, we), 2), "text": s["text"]})

    # --- jump-cut timeline (same as V2: silences >0.5s out, speed 1) ---
    sil = c2.detect_silences(args.input)
    keeps, cur, removed = [], ws, []
    for ss, se in sil:
        ss2, se2 = max(ss, ws), min(se, we)
        if se2 <= ws or ss2 >= we: continue
        if ss2 > cur: keeps.append((cur, ss2))
        removed.append({"src_start": round(ss2, 2), "src_end": round(se2, 2), "seconds": round(se2 - ss2, 2)})
        cur = max(cur, se2)
    if cur < we: keeps.append((cur, we))
    keeps = [(a, b) for a, b in keeps if b - a > 0.25]
    subs, t_out = [], 0.0
    for a, b in keeps:
        subs.append({"src_start": a, "src_end": b, "speed": 1.0, "zoom": False,
                     "out_start": round(t_out, 3), "out_dur": b - a, "out_end": round(t_out + b - a, 3)})
        t_out += b - a
    total_out = t_out
    print(f"KEEPS {keeps}  out duration {total_out:.2f}s  removed {removed}", flush=True)

    def src_to_out(t):
        for s in subs:
            if s["src_start"] - 0.01 <= t <= s["src_end"] + 0.01:
                return s["out_start"] + (t - s["src_start"])
        return None

    # --- faces + zoom plan ---
    print("Sampling faces (YuNet)...", flush=True)
    det_kind, samples = sample_faces(args.input, ws, we)
    n_with = sum(1 for v in samples.values() if v)
    print(f"detector={det_kind} samples={len(samples)} with_faces={n_with}", flush=True)
    if n_with < len(samples) * 0.5:
        print("FACE DETECTION FAILED on this footage — stopping per instructions.", flush=True)
        sys.exit(2)
    rms = c2.rms_per_halfsec(args.input, work)
    zooms = plan_zooms(samples, rms)
    for z in zooms:
        z["out_in_start"] = round(src_to_out(z["src_in_start"]), 2)
        z["out_hold"] = [round(src_to_out(z["src_in_end"]), 2), round(src_to_out(z["src_hold_end"]), 2)]
        z["out_end"] = round(src_to_out(z["src_out_end"]), 2)
        print(f"ZOOM {z['name']}: out {z['out_in_start']}->{z['out_end']} factor={z['zoom_factor']} "
              f"target={z.get('seed_face_box', z.get('center'))}", flush=True)

    # --- captions (reuse V2 ASS builder; hook = strongest line) ---
    hook_seg = max(segs, key=lambda s: c2.kw_score(s["text"]))
    ass_path = os.path.join(work, "caps.ass")
    c2.build_ass(segs, subs, ws, we, hook_seg["text"], ass_path)

    # --- per-frame render with snap zooms + gentle wide pan ---
    cap = cv2.VideoCapture(args.input)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    frame_step = max(1, int(round(src_fps / FPS)))
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         os.path.join(work, "silent.mp4")], stdin=subprocess.PIPE)
    n_out = int(total_out * FPS)
    src_idx = -1; cur_frame = None
    for i in range(n_out):
        t_out_f = i / FPS
        # map output frame to source time
        t_src = None
        for s in subs:
            if s["out_start"] - 1e-6 <= t_out_f < s["out_end"] - 1e-6 or i == n_out - 1:
                t_src = s["src_start"] + (t_out_f - s["out_start"]); break
        if t_src is None: t_src = subs[-1]["src_end"] - 0.01
        need = int(round(t_src * src_fps))
        while src_idx < need:
            ok, fr = cap.read()
            if not ok: break
            src_idx += 1; cur_frame = fr
        if cur_frame is None: break
        # wide centre: gentle pan, ping-pong ±45px around x=640
        wcx = 640.0 + 45.0 * math.sin(t_out_f * 2 * math.pi / 55.0); wcy = 360.0
        p, zf, tcx, tcy, _z = zoom_state(zooms, t_src)
        if p > 0 and tcx is not None:
            scale = 1.0 + (zf - 1.0) * p
            ccx = wcx + (tcx - wcx) * p; ccy = wcy + (tcy - wcy) * p
        else:
            scale, ccx, ccy = 1.0, wcx, wcy
        cw, ch = BASE_CROP_W / scale, BASE_CROP_H / scale
        x0 = min(max(ccx - cw / 2, 0.0), 1280.0 - cw); y0 = min(max(ccy - ch / 2, 0.0), 720.0 - ch)
        crop = cv2.getRectSubPix(cur_frame, (int(round(cw)), int(round(ch))),
                                 (float(x0 + cw / 2), float(y0 + ch / 2)))
        frame = cv2.resize(crop, (OUT_W, OUT_H), interpolation=cv2.INTER_LINEAR)
        proc.stdin.write(frame.tobytes())
        if i % 300 == 0: print(f"  frame {i}/{n_out} src={t_src:.1f} scale={scale:.2f}", flush=True)
    proc.stdin.close(); proc.wait(); cap.release()
    print("silent video rendered", flush=True)

    # --- audio: same jump cuts, loudnorm + aresample=48000 ---
    af_parts, af_labels = [], []
    for j, (a, b) in enumerate(keeps):
        af_parts.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS[a{j}]")
        af_labels.append(f"[a{j}]")
    af = ";".join(af_parts) + ";" + "".join(af_labels) + \
         f"concat=n={len(keeps)}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]"
    audio_path = os.path.join(work, "audio.m4a")
    c2.run(["ffmpeg", "-y", "-v", "error", "-i", args.input, "-filter_complex", af,
            "-map", "[aout]", "-c:a", "aac", "-b:a", "160k", audio_path])

    # --- final: burn captions, mux ---
    out_path = os.path.join(args.out, "v3-clip.mp4")
    ass_esc = ass_path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    c2.run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(work, "silent.mp4"), "-i", audio_path,
            "-vf", f"ass={ass_esc}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "copy", "-shortest", out_path])
    info = c2.probe(out_path)

    zoom_log = []
    for z in zooms:
        e = {"name": z["name"], "kind": z["kind"], "target": z["target"],
             "zoom_factor": z["zoom_factor"],
             "zoom_in_out": [z["out_in_start"], round(z["out_in_start"] + SNAP_FRAMES / FPS, 2)],
             "hold_out": z["out_hold"], "zoom_out_out": [z["out_hold"][1], z["out_end"]],
             "src_range": [z["src_in_start"], z["src_out_end"]]}
        if z["kind"] == "gesture":
            e["center_src_xy"] = z["center"]
        else:
            e["seed_face_box"] = z["seed_face_box"]
        zoom_log.append(e)
    manifest = {
        "source": os.path.abspath(args.input), "src_offset_in_original": args.src_offset,
        "window_in_source": {"start": ws, "end": we},
        "hook_title": hook_seg["text"],
        "detector": det_kind, "face_samples": len(samples), "samples_with_faces": n_with,
        "jump_cuts": {"count": len(removed), "seconds_removed": round(sum(r["seconds"] for r in removed), 2),
                      "removed": removed},
        "snap_zooms": zoom_log,
        "speed_effects": "none kept in V3 (snap zooms are the priority; V2 slow-mo/fast dropped so zooms don't fight them)",
        "pan": "gentle wide-shot pan ±45px, 55s period (wide shots only; zoom holds follow the face track)",
        "output": {"file": "v3-clip.mp4", **info},
    }
    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("FINAL:", json.dumps(info), flush=True)
    print("DONE", flush=True)

if __name__ == "__main__":
    main()
