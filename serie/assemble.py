"""Assemblage d'un épisode à partir de plusieurs rushs 4K HDR : piste son (segments A), image synchrone ou plans de coupe (B),
conversion SDR 1080x1920 30 i/s à la volée, avec cache par morceau.
Usage : python3 assemble.py edl.py [--audio-only] [--dry]
Sorties dans le dossier de l'EDL : base_v.mp4, base.wav, source_edit.mov, timemap.json
Options de son d'un segment : gain (dB, après mise à niveau), gain_abs (dB, sans mise à niveau), fade (fondus des bords, s),
fadeout (fondu de sortie long), son_fin (le son s'arrête à cet instant du segment, en secondes) et son_fondu (durée de ce fondu)."""
import sys, os, json, subprocess, hashlib, wave, importlib.util
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from rushs import src, dossier, TRAVAIL

spec = importlib.util.spec_from_file_location("edl", sys.argv[1]); edl = importlib.util.module_from_spec(spec); spec.loader.exec_module(edl)
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
FPS = getattr(edl, "FPS", 30)
SR = 48000
CACHE = f"{TRAVAIL}/pieces"; os.makedirs(CACHE, exist_ok=True)
VF_VER = "mobius130-v1"
SW, SH = 2160, 3840            # image source après rotation
LUTS = getattr(edl, "LUTS", {})                # table de couleur par rush (éclairage très coloré) : {"120000": "/chemin/table.cube"} ;
#                                                 un segment ou un plan de coupe peut porter la sienne (lut="/chemin/autre.cube")
VOIX_NETTE = getattr(edl, "VOIX_NETTE", False)  # prend c<rush>/audio48k_net.wav (voix nettoyée) pour les segments de parole, s'il existe


def fr(t):
    return int(round(t * FPS))


# ---------------------------------------------------------------- timeline des segments A
segs, t = [], 0
for s in edl.SEGS:
    s = dict(s); n = fr(s["b"] - s["a"])
    s["n"] = n; s["out_f"] = t; s["out_a"] = t / FPS; s["out_b"] = (t + n) / FPS
    s["b"] = s["a"] + n / FPS
    segs.append(s); t += n
TOTAL_F = t
MAIN = TOTAL_F / FPS
byid = {s["id"]: s for s in segs}
print(f"{len(segs)} segments, durée {MAIN:.2f}s ({TOTAL_F} images)")


def out_time(seg_id, src_t=None, off=None):
    s = byid[seg_id]
    return s["out_a"] + (off if off is not None else (src_t - s["a"]))


# ---------------------------------------------------------------- plans de coupe (B)
brolls = []
for b in getattr(edl, "BROLL", []):
    b = dict(b)
    if "at_src" in b: start = out_time(b["over"], src_t=b["at_src"])
    else: start = out_time(b["over"], off=b.get("at", 0.0))
    f0 = fr(start); n = fr(b["dur"])
    if "until" in b:                               # ("id", src_t) : fin calée sur un instant d'un segment A
        n = fr(out_time(b["until"][0], src_t=b["until"][1])) - f0
    b["f0"], b["n"] = f0, n
    brolls.append(b)
brolls.sort(key=lambda b: b["f0"])
for i in range(len(brolls) - 1):
    assert brolls[i]["f0"] + brolls[i]["n"] <= brolls[i + 1]["f0"], f"plans de coupe qui se chevauchent : {brolls[i]} / {brolls[i+1]}"

# ---------------------------------------------------------------- morceaux vidéo
pieces = []   # dict(clip, src_t, n, z, cx, cy, f0, kind)


def add_follow(f0, f1):
    """image synchrone des segments A entre les images f0 et f1"""
    for s in segs:
        a, b = max(f0, s["out_f"]), min(f1, s["out_f"] + s["n"])
        if b > a:
            v = s.get("v", {})
            vclip = s.get("vclip", s["clip"]); voff = s.get("voff", 0.0)     # image d'un autre rush que le son (rare)
            pieces.append(dict(clip=vclip, src_t=s["a"] + voff + (a - s["out_f"]) / FPS, n=b - a, f0=a, kind="A", seg=s["id"], lut=s.get("lut") or LUTS.get(vclip),
                               z=v.get("z", 1.0), cx=v.get("cx", 0.5), cy=v.get("cy", 0.5), z1=v.get("z1"), dur_seg=s["n"], off=(a - s["out_f"])))


cur = 0
for b in brolls:
    if b["f0"] > cur: add_follow(cur, b["f0"])
    v = b.get("v", {})
    pieces.append(dict(clip=b["clip"], src_t=b["a"], n=b["n"], f0=b["f0"], kind="B", seg=b.get("id", "b"), lut=b.get("lut") or LUTS.get(b["clip"]),
                       z=v.get("z", 1.0), cx=v.get("cx", 0.5), cy=v.get("cy", 0.5), z1=v.get("z1"), speed=b.get("speed", 1.0), dur_seg=b["n"], off=0))
    cur = b["f0"] + b["n"]
if cur < TOTAL_F: add_follow(cur, TOTAL_F)
pieces.sort(key=lambda p: p["f0"])
assert sum(p["n"] for p in pieces) == TOTAL_F, (sum(p["n"] for p in pieces), TOTAL_F)


def vf_for(p):
    z, cx, cy = p["z"], p["cx"], p["cy"]
    chain = [f"fps={FPS}"] if p.get("speed", 1.0) == 1.0 else [f"setpts=PTS/{p['speed']}", f"fps={FPS}"]
    z1 = p.get("z1"); zb = min(z, z1) if z1 else z   # zoom progressif z -> z1 : on part du cadre le plus large des deux
    if zb != 1.0:
        cw, ch = int(SW / zb) // 2 * 2, int(SH / zb) // 2 * 2
        # décalage toujours pair : sur du 4:2:0 10 bits, un décalage impair lit la couleur de travers et brûle toute l'image
        x, y = int((SW - cw) * cx) // 2 * 2, int((SH - ch) * cy) // 2 * 2
        chain.append(f"crop={cw}:{ch}:{x}:{y}")
    LW, LH = (1296, 2304) if z1 else (1080, 1920)   # marge de définition pour l'avancée, ramenée à 1080 x 1920 à la fin
    fin = "yuv444p" if z1 else "yuv420p"
    if p.get("lut"):                                # table 3D : entrée HLG BT.2020, sortie BT.709 (balance des blancs comprise)
        chain.append(f"zscale=w={LW}:h={LH}:filter=lanczos,format=gbrp16le,lut3d=file={p['lut']}:interp=tetrahedral,"
                     f"scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format={fin}")
    else:
        chain.append(f"zscale=w={LW}:h={LH}:filter=lanczos:t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
                     f"zscale=t=bt709:m=bt709:r=tv,format={fin}")
    if z1:                                          # crop ne relit pas w et h à chaque image : l'avancée se fait ici, au centième de pixel
        q = f"({zb}/({z}+({z1}-{z})*(on+{p['off']})/{max(1, p['dur_seg'] - 1)}))"
        gx, gy = f"(1-{q})*{cx}", f"(1-{q})*{cy}"
        chain.append(f"perspective=x0='W*{gx}':y0='H*{gy}':x1='W*({gx}+{q})':y1='H*{gy}':x2='W*{gx}':y2='H*({gy}+{q})':"
                     f"x3='W*({gx}+{q})':y3='H*({gy}+{q})':interpolation=cubic:sense=source:eval=frame,scale=1080:1920:flags=lanczos,format=yuv420p")
    return ",".join(chain)


_lut_cle = {}


def lut_cle(chemin):
    if chemin not in _lut_cle: _lut_cle[chemin] = hashlib.md5(open(chemin, "rb").read()).hexdigest()[:12]
    return _lut_cle[chemin]


def piece_path(p):
    key = json.dumps([p["clip"], round(p["src_t"], 4), p["n"], p["z"], p["cx"], p["cy"], p.get("z1"), p.get("speed", 1.0),
                      p["off"] if p.get("z1") else 0, p["dur_seg"] if p.get("z1") else 0, VF_VER, FPS]
                     + ([lut_cle(p["lut"])] if p.get("lut") else []) + (["zoom-v2"] if p.get("z1") else []))
    return f"{CACHE}/{hashlib.md5(key.encode()).hexdigest()[:16]}.mp4"


def render_piece(p):
    out = piece_path(p)
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        return out, False
    dur = p["n"] / FPS * p.get("speed", 1.0) + 0.6
    tmp = out + ".tmp.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, p['src_t']):.4f}", "-t", f"{dur:.3f}", "-i", src(p["clip"]), "-an",
           "-vf", vf_for(p), "-frames:v", str(p["n"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-video_track_timescale", "15360", tmp]
    subprocess.run(cmd, check=True)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames",
                            "-of", "csv=p=0", tmp], capture_output=True, text=True).stdout.strip() or 0)
    assert n == p["n"], f"morceau incomplet {p} : {n} images"
    os.replace(tmp, out)
    return out, True


# ---------------------------------------------------------------- son
_aud = {}


def audio(clip, net=False):
    if net and os.path.exists(f"{dossier(clip)}/audio48k_net.wav"): return audio(clip + "/net")
    if clip not in _aud:
        nom = "audio48k_net.wav" if clip.endswith("/net") else "audio48k.wav"
        with wave.open(f"{dossier(clip.split('/')[0])}/{nom}") as w:
            ch = w.getnchannels(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            x = x.reshape(-1, ch)
            if ch == 1: x = np.repeat(x, 2, axis=1)
        _aud[clip] = x[:, :2]
    return _aud[clip]


def active_rms_db(x):
    m = x.mean(1); f = int(0.02 * SR); k = len(m) // f
    if k < 3: return -30.0
    db = 20 * np.log10(np.sqrt((m[:k * f].reshape(k, f) ** 2).mean(1) + 1e-12))
    thr = np.percentile(db, 95) - 18
    act = db[db > thr]
    return float(10 * np.log10(np.mean(10 ** (act / 10))))


def take(clip, a, n_samples, fade=0.008, net=False):
    x = audio(clip, net); i0 = int(round(a * SR))
    seg = x[max(0, i0):max(0, i0) + n_samples].copy()
    if len(seg) < n_samples: seg = np.concatenate([seg, np.zeros((n_samples - len(seg), 2), np.float32)])
    k = int(fade * SR)
    if k and len(seg) > 2 * k:
        r = np.linspace(0, 1, k, dtype=np.float32)[:, None]; seg[:k] *= r; seg[-k:] *= r[::-1]
    return seg


def build_audio():
    out = np.zeros((int(round(MAIN * SR)) + SR, 2), np.float32)
    TARGET = {"voix": -20.0, "nat": -27.0}
    info = []
    for s in segs:
        n = int(round(s["n"] / FPS * SR))
        kind = s.get("kind", "voix")
        x = take(s["clip"], s["a"], n, fade=s.get("fade", 0.008), net=VOIX_NETTE and kind == "voix")
        lvl = active_rms_db(x)
        g = TARGET[kind] - lvl + s.get("gain", 0.0)
        g = float(np.clip(g, -30, 24))
        if "gain_abs" in s: g = float(s["gain_abs"])     # gain imposé, sans mise à niveau (un bout de plan sans parole)
        if s.get("son_fin") is not None:                  # le son s'arrête avant l'image du segment (une phrase qu'on ne garde pas)
            k1 = max(0, min(n, int(round(s["son_fin"] * SR)))); kf = min(k1, int(s.get("son_fondu", 0.12) * SR))
            if kf: x[k1 - kf:k1] *= np.linspace(1, 0, kf, dtype=np.float32)[:, None]
            x[k1:] = 0
        i0 = int(round(s["out_a"] * SR))
        if s.get("fadeout"):                              # fondu de sortie long (plan de fin)
            k = min(n, int(s["fadeout"] * SR)); x[-k:] *= np.linspace(1, 0, k, dtype=np.float32)[:, None]
        out[i0:i0 + n] += x * (10 ** (g / 20))
        info.append((s["id"], round(lvl, 1), round(g, 1)))
    for b in brolls:
        if b.get("nat") is None: continue
        n = int(round(b["n"] / FPS * SR * b.get("speed", 1.0)))
        x = take(b.get("nat_clip", b["clip"]), b.get("nat_a", b["a"]), n, fade=0.12)     # son d'un autre plan si celui-ci porte une voix
        if b.get("speed", 1.0) != 1.0: continue          # pas de son naturel sur un plan ralenti ou accéléré
        lvl = active_rms_db(x); g = float(np.clip(b["nat"] - lvl, -40, 20))
        i0 = int(round(b["f0"] / FPS * SR))
        out[i0:i0 + n] += x * (10 ** (g / 20))
    bed = getattr(edl, "BED", None)
    if bed:                                             # nappe d'ambiance sous l'interview : seulement si un micro coupe vraiment le son entre les phrases (LISEZ-MOI, « Souffle »)
        x = audio(bed["clip"]); loop = x[int(bed["a"] * SR):int(bed["b"] * SR)].copy()
        r = float(np.sqrt((loop ** 2).mean()) + 1e-9); loop = np.clip(loop, -3 * r, 3 * r)
        g = 10 ** (bed["level"] / 20) / float(np.sqrt((loop ** 2).mean()) + 1e-9)
        t0 = int(byid[bed["from"]]["out_a"] * SR); t1 = int(byid[bed["to"]]["out_a"] * SR); n = t1 - t0
        xf = int(1.0 * SR); ramp = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
        tile = loop.copy(); tile[:xf] *= ramp; tile[-xf:] *= ramp[::-1]
        buf = np.zeros((n, 2), np.float32); pos = 0
        while pos < n:
            k = min(len(tile), n - pos); buf[pos:pos + k] += tile[:k]; pos += len(tile) - xf
        f = int(0.6 * SR); rf = np.linspace(0, 1, f, dtype=np.float32)[:, None]; buf[:f] *= rf; buf[-f:] *= rf[::-1]
        out[t0:t0 + n] += buf * g
    out = out[:int(round(MAIN * SR))]
    pk = float(np.abs(out).max())
    if pk > 0.97: out *= 0.97 / pk
    with wave.open(f"{WD}/base.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
    print("son : niveaux actifs et gains par segment", info, "| crête avant mise à l'échelle %.2f" % pk)


# ---------------------------------------------------------------- exécution
json.dump({"fps": FPS, "main": MAIN, "segs": [dict({k: s[k] for k in ("id", "clip", "a", "b", "out_a", "out_b")}, kind=s.get("kind", "voix")) for s in segs],
           "pieces": [{k: p[k] for k in ("clip", "src_t", "n", "f0", "kind", "seg")} for p in pieces]}, open(f"{WD}/timemap.json", "w"), indent=1)
for s in segs:
    print(f"  {s['out_a']:7.2f} -> {s['out_b']:7.2f}  {s['id']:<10} {s['clip']} {s['a']:.2f}-{s['b']:.2f}")
for p in pieces:
    if p["kind"] == "B": print(f"  B {p['f0']/FPS:7.2f} +{p['n']/FPS:5.2f}s  {p['clip']} @{p['src_t']:.2f} z={p['z']}")
if "--dry" in sys.argv: sys.exit(0)
build_audio()
if "--audio-only" in sys.argv: sys.exit(0)
lst = []
for i, p in enumerate(pieces):
    path, fresh = render_piece(p)
    lst.append(path)
    if fresh: print(f"  morceau {i+1}/{len(pieces)} rendu ({p['clip']} @{p['src_t']:.2f}, {p['n']} images)", flush=True)
with open(f"{WD}/concat.txt", "w") as f:
    for p in lst: f.write(f"file '{p}'\n")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{WD}/concat.txt", "-c", "copy", f"{WD}/base_v.mp4"], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{WD}/base_v.mp4", "-i", f"{WD}/base.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-c:a", "pcm_s16le", "-shortest", f"{WD}/source_edit.mov"], check=True)
r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=nb_frames,codec_name", "-of", "default=nw=1", f"{WD}/source_edit.mov"],
                   capture_output=True, text=True).stdout.replace("\n", " ")
print("source_edit.mov :", r)
