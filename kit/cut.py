"""Recoupe d'une vidéo (silences, hésitations, zooms alternés) + carte de fin, pilotée par plan.py.
Usage : python3 cut.py plan.py [--plan-only]
Sorties : base.mp4 (vidéo seule), base.wav, timemap.json (correspondance temps source -> temps sortie)."""
import json, subprocess, wave, sys, os, importlib.util
import numpy as np
import cv2
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)
from vidlib import C, charger_charte

spec = importlib.util.spec_from_file_location("plan", sys.argv[1]); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
P = plan.PLAN
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
if P.get("charte"):
    charger_charte(P["charte"] if os.path.isabs(P["charte"]) else os.path.join(WD, P["charte"]))
SRC = P["source"]
FPS = P.get("fps", 30)
W, H = P.get("size", (1080, 1920))
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=nb_frames,r_frame_rate",
                                  "-of", "json", SRC], capture_output=True, text=True).stdout)
DUR = float(info["format"]["duration"])
CLIP_END = P.get("clip_end", DUR)
END_CARD = P.get("end_card", {}).get("dur", 0)
cut_cfg = P.get("cut", {})
PROTECT = P.get("protect", [])
NOZOOM = P.get("nozoom", []) + PROTECT


def protected(a, b):
    return any(a < pb and b > pa for pa, pb in PROTECT)


cuts = []
if cut_cfg:
    min_sil = cut_cfg.get("min_silence", 0.62)
    kb, ka = cut_cfg.get("keep_before", 0.22), cut_cfg.get("keep_after", 0.16)
    for a, b in json.load(open(f"{WD}/silences.json")):
        if b - a < min_sil or protected(a, b):
            continue
        ca, cb = a + kb, b - ka
        if cb - ca > 0.12:
            cuts.append((ca, cb))
    cuts += [tuple(c) for c in cut_cfg.get("manual", [])]
cuts.append((CLIP_END, DUR + 1))
cuts.sort()
merged = []
for a, b in cuts:
    if merged and a <= merged[-1][1]:
        merged[-1] = (merged[-1][0], max(merged[-1][1], b))
    else:
        merged.append((a, b))
kept, t = [], 0.0
for a, b in merged:
    if a > t: kept.append((t, a))
    t = max(t, b)
if t < DUR: kept.append((t, DUR))
total = sum(b - a for a, b in kept)
print(f"{len(merged)} coupes, {total:.1f}s gardées sur {DUR:.1f}s ({DUR - total:.1f}s retirées)")

zoom_on = bool(cut_cfg) and cut_cfg.get("zoom", 1.14) > 1.0
ZOOM = cut_cfg.get("zoom", 1.14)
ZOOM_EVERY = cut_cfg.get("zoom_every", 7.0)
FACE = tuple(P.get("face", (W // 2, int(H * 0.33))))


def in_nozoom(t):
    return any(a <= t < b for a, b in NOZOOM)


plan_z, state, acc = [], 0, 0.0
for a, b in kept:
    if not zoom_on or in_nozoom(a) or in_nozoom(b - 0.01):
        z = 1.0; acc = 0.0
    else:
        acc += b - a
        if acc > ZOOM_EVERY: state ^= 1; acc = 0.0
        z = 1.0 if state == 0 else ZOOM
    plan_z.append((a, b, z))

frames, timemap = [], []
for a, b, z in plan_z:
    n = int(round((b - a) * FPS))
    timemap.append({"src_a": round(a, 4), "src_b": round(b, 4), "out_a": round(len(frames) / FPS, 4)})
    frames += [(a + k / FPS, z) for k in range(n)]
main_dur = len(frames) / FPS
json.dump({"segments": timemap, "main_dur": main_dur, "end_card": END_CARD, "fps": FPS}, open(f"{WD}/timemap.json", "w"), indent=1)
print(f"sortie {main_dur:.2f}s + carte de fin {END_CARD}s")
if "--plan-only" in sys.argv:
    sys.exit(0)

# ---- audio
with wave.open(f"{WD}/audio48k.wav") as w:
    sr, ch = w.getframerate(), w.getnchannels()
    pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32)
xf = int(0.006 * sr); ramp = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
pieces = []
for a, b, z in plan_z:
    seg = pcm[int(round(a * sr)):int(round(b * sr))].copy()
    if len(seg) > 2 * xf:
        seg[:xf] *= ramp; seg[-xf:] *= ramp[::-1]
    pieces.append(seg)
audio = np.concatenate(pieces)
want = int(round(main_dur * sr))
audio = np.concatenate([audio, np.zeros((max(0, want - len(audio)), ch), np.float32)])[:want]
audio = np.concatenate([audio, np.zeros((int(END_CARD * sr), ch), np.float32)])
with wave.open(f"{WD}/base.wav", "wb") as w:
    w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(np.clip(audio, -32768, 32767).astype(np.int16).tobytes())

# ---- vidéo
cap = cv2.VideoCapture(SRC)
src_fps = cap.get(cv2.CAP_PROP_FPS)
nb = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                        "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                        f"{WD}/base.mp4"], stdin=subprocess.PIPE)
cur_idx, frame, written = -1, None, 0
for st, z in frames:
    idx = min(int(round(st * src_fps)), nb - 1)
    while cur_idx < idx:
        ok, fr = cap.read()
        if not ok: break
        cur_idx += 1; frame = fr
    if frame.shape[1] != W or frame.shape[0] != H:
        frame = cv2.resize(frame, (W, H), interpolation=cv2.INTER_AREA)
    if z == 1.0:
        out = frame
    else:
        cw, chh = int(W / z), int(H / z)
        x0 = max(0, min(W - cw, int(FACE[0] - cw * (FACE[0] / W)))); y0 = max(0, min(H - chh, int(FACE[1] - chh * (FACE[1] / H))))
        out = cv2.resize(frame[y0:y0 + chh, x0:x0 + cw], (W, H), interpolation=cv2.INTER_LANCZOS4)
    enc.stdin.write(out.tobytes()); written += 1
    if written % 3000 == 0: print(f"  {written}/{len(frames)}", flush=True)
bg = np.zeros((H, W, 3), np.uint8)
c = P.get("end_card", {}).get("color", C["fond"]); bg[:] = (int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16))
for k in range(int(END_CARD * FPS)):
    enc.stdin.write(bg.tobytes())
enc.stdin.close(); enc.wait()
print("base.mp4 et base.wav écrits")
