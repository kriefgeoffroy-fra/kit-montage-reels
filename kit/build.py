"""Assemblage final piloté par plan.py : textes derrière le sujet, overlays ASS, sous-titres, SFX, export propre.
Usage : python3 build.py plan.py [behind|ass|all]   (behind = ne rend que les segments « derrière », ass = n'écrit que le .ass)
Si le plan a une section "cut", lancer cut.py avant ; sinon la source est utilisée telle quelle (timemap identité)."""
import os, sys, subprocess, json, bisect, importlib.util
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)
from vidlib import *
from segment import person_mask
from captions import apply as cap_apply, cards

spec = importlib.util.spec_from_file_location("plan", sys.argv[1]); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
P = plan.PLAN
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
if P.get("charte"):                                  # charte propre à cette vidéo (sinon kit/charte.json)
    charger_charte(P["charte"] if os.path.isabs(P["charte"]) else os.path.join(WD, P["charte"]))
stage = sys.argv[2] if len(sys.argv) > 2 else "all"
OUTDIR = f"{WD}/{P.get('name', 'out')}"; os.makedirs(OUTDIR, exist_ok=True)
FPS = P.get("fps", 30)
EC = P.get("end_card", {}); END_CARD = EC.get("dur", 0)

if P.get("cut"):
    tm = json.load(open(f"{WD}/timemap.json"))
    SEGS, MAIN = tm["segments"], tm["main_dur"]
    BASE_V, BASE_A = f"{WD}/base.mp4", f"{WD}/base.wav"
else:
    DUR = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", P["source"]],
                               capture_output=True, text=True).stdout)
    MAIN = P.get("clip_end", DUR)
    SEGS = [{"src_a": 0.0, "src_b": MAIN, "out_a": 0.0}]
    BASE_V = BASE_A = None
TOTAL = MAIN + END_CARD
_A = [s["src_a"] for s in SEGS]


def m(t):
    """temps source -> temps sortie (dans une coupe : début du segment suivant)"""
    i = bisect.bisect_right(_A, t) - 1
    if i < 0: return 0.0
    s = SEGS[i]
    if t <= s["src_b"]: return s["out_a"] + (t - s["src_a"])
    return SEGS[i + 1]["out_a"] if i + 1 < len(SEGS) else MAIN


def pieces(t0, t1, excl):
    out, cur = [], t0
    for a, b in sorted(excl):
        if b <= cur or a >= t1: continue
        if a > cur: out.append((cur, a))
        cur = max(cur, b)
    if cur < t1: out.append((cur, t1))
    return [(m(a), m(b)) for a, b in out if m(b) - m(a) > 0.4]


# ---------------- textes derrière le sujet
BEHIND = []
for t0, t1, text, size in P.get("behind", []):
    o0 = m(t0); o1 = max(o0 + 3.0, m(t1))
    for pa, pb in P.get("protect", []):          # ne jamais chevaucher un insert
        if o0 < m(pa) < o1: o1 = m(pa) - 0.1; o0 = min(o0, o1 - 3.0)
    BEHIND.append((round(o0, 3), round(o1, 3), text, size))
if stage in ("behind", "all"):
    src_for_behind = BASE_V or P["source"]
    for i, (t0, t1, text, size) in enumerate(BEHIND):
        out = f"{OUTDIR}/behind_{i}.mp4"
        if os.path.exists(out) and os.path.getsize(out) > 1000: continue
        d = render_behind_segment(src_for_behind, t0, t1, text, out, size=size, mask_fn=person_mask,
                                  y_center=P.get("behind_y", 430))
        print(f"derrière {i} {text}: {d:.2f}s", flush=True)
    if stage == "behind": sys.exit(0)

# ---------------- overlays ASS
a = Ass()
hk = P.get("hook")
# contour et ombre de l'accroche, comme les sous-titres : sans eux, un titre blanc disparaît sur un mur clair (essai du
# kit par un nouvel utilisateur, 7/12/2026) ; "hook": {..., "contour": False} revient au titre nu
CONTOUR = "\\bord5\\3c&H000000&\\shad3\\4c&H000000&\\4a&H60&"
if hk:
    ct = CONTOUR if hk.get("contour", True) else ""
    a.text(hk["t0"], hk["t1"], 540, 300, hk["title"], style="Big", size=hk.get("size", 92), fadein=0.2, fadeout=0.2, slide=30, extra=ct)
    if hk.get("sub"): a.text(hk["t0"] + 0.2, hk["t1"], 540, 392, hk["sub"], style="Small", size=52, color=C["accent"], fadein=0.25, fadeout=0.2, slide=30, extra=ct)
nc = P.get("name_card")
if nc:
    n0, n1 = m(nc["t0"]), m(nc["t1"])
    a.text(n0, n1, 70, 290, nc["name"], style="Big", size=64, an=4, fadein=0.25, fadeout=0.25, slide=24)
    a.text(n0 + 0.1, n1, 70, 352, nc["role"], style="Small", size=40, color=C["accent"], an=4, fadein=0.25, fadeout=0.25, slide=24)
for c in P.get("cards", []):        # (t0, t1, "gros texte", "petit texte", x, y)  zone poitrine/haut
    t0, t1, big, small, x, y = c
    a.text(m(t0), m(t1), x, y, big, style="Big", size=230, color=C["accent"], an=4, fadein=0.12, fadeout=0.2,
           extra="\\fscx60\\fscy60\\t(0,160,\\fscx100\\fscy100)")
    a.text(m(t0) + 0.25, m(t1), x + 210, y - 40, small, style="Lt", size=52, an=4, fadein=0.2, fadeout=0.2, slide=20)
for text, t0, t1 in P.get("tags", []):
    for o0, o1 in pieces(t0, t1, P.get("protect", [])):
        a.tag(o0, o1, text)
for lt in P.get("lower_thirds", []):
    t0, t1, text = lt[:3]; y = lt[3] if len(lt) > 3 else 1470
    a.lower_third(m(t0), m(t1), text, y=y)
for st in P.get("stacks", []):
    a.stack([(txt, m(t)) for txt, t in st["items"]], m(st["end"]), x=st.get("x", 90), y0=st.get("y0", 1300),
            size=st.get("size", 54), gap=st.get("gap"))
for cp in P.get("captions_over", []):   # légende au-dessus d'un insert : (t0, t1, texte, x_droite, y_bas)
    t0, t1, text, xr, yb = cp
    lines = wrap(text, F_XBOLD, 40, 560); lw = max(text_w(l, F_XBOLD, 40) for l in lines)
    bh = len(lines) * 48 + 36; bw = lw + 70
    a.box(m(t0), m(t1), xr - bw, yb - bh, bw, bh, slide=24)
    a.rect(m(t0), m(t1), xr - bw, yb - bh + 14, 8, bh - 28, slide=24, layer=1)
    a.text(m(t0), m(t1), xr - 26, yb - bh // 2, "\\N".join(lines), style="Lt", size=40, an=6, slide=24, layer=2)

# sous-titres dynamiques
def garde_mot(w):
    """Un mot reste dans les sous-titres s'il est dit dans une partie gardée. Celui d'un passage coupé en sort (avant le
    7/12/2026, m() le ramenait au début du segment suivant : un aparté coupé s'affichait encore 0,25 s, essai du kit par
    un nouvel utilisateur). Exception : le premier mot après une pause, que la transcription place souvent 0,1 à 0,5 s
    trop tôt, donc dans la coupe ; il reste s'il finit au plus 0,35 s avant la reprise (mesuré : de -0,29 à +0,22 s)."""
    s, e = w["s"], max(w["e"], w["s"])
    if any(sg["src_a"] <= s <= sg["src_b"] for sg in SEGS):
        return True
    suivant = [sg["src_a"] for sg in SEGS if sg["src_a"] > s]
    return bool(suivant) and suivant[0] - e <= 0.35


if P.get("captions"):
    words = cap_apply(json.load(open(f"{WD}/words.json")), P.get("corrections", []), P.get("nocap", []))
    if P.get("cut"):
        n_avant = len(words); words = [w for w in words if garde_mot(w)]
        if len(words) < n_avant:
            print(f"sous-titres : {n_avant - len(words)} mot(s) des passages coupés retiré(s)", flush=True)
    UP = [(m(a0), m(b0)) for a0, b0 in P.get("captions_up", [])]
    LOW = [(m(a0), m(b0)) for a0, b0 in P.get("captions_low", [])]
    LOW += [(m(lt[0]), m(lt[1])) for lt in P.get("lower_thirds", [])]      # un bandeau bas : sous-titre remonté
    CS = P.get("caption_size", 64)
    ALL = cards(words)
    for ci, card in enumerate(ALL):
        wo = [(w["w"], m(w["s"]), m(w["e"])) for w in card]
        nxt = m(ALL[ci + 1][0]["s"]) if ci + 1 < len(ALL) else 1e9
        lines, cur = [], []
        for txt, s, e in wo:
            if cur and text_w(" ".join(cur + [txt]), F_XBOLD, CS) > 900: lines.append(cur); cur = [txt]
            else: cur.append(txt)
        if cur: lines.append(cur)
        starts = [s for _, s, _ in wo]; c0 = starts[0]; c1 = min(wo[-1][2] + 0.25, nxt - 0.01, MAIN)   # rien sur la carte de fin
        if c0 >= MAIN: continue
        y = P.get("caption_y", 1400)
        if any(u0 <= c0 <= u1 for u0, u1 in UP): y = 360
        elif any(u0 <= c0 <= u1 for u0, u1 in LOW): y = 1290
        for j in range(len(wo)):
            t0 = starts[j] if j > 0 else c0; t1 = starts[j + 1] if j + 1 < len(wo) else c1
            if t1 <= t0 + 0.02: continue
            parts, idx = [], 0
            for ln in lines:
                seg = []
                for t in ln:
                    seg.append(f"{{\\1c{col(C['accent'])}}}{t}{{\\1c{col(C['texte'])}}}" if idx == j else t); idx += 1
                parts.append(" ".join(seg))
            pop = "\\fscx94\\fscy94\\t(0,90,\\fscx100\\fscy100)" if j == 0 else ""
            a.ev.append((3, t0, t1, "Cap", f"{{\\an5\\pos(540,{y})\\fs{CS}\\3c&H000000&\\bord6\\shad3\\4c&H000000&\\4a&H60&{pop}}}{'\\N'.join(parts)}"))

# chute : bandeau, flash, tampon
sfx = []
for t in P.get("flash", []):
    a.flash(m(t)); sfx.append((m(t), "boom", P.get("boom_gain", 0.45)))
for s in P.get("stamps", []):
    a.stamp(m(s["t"]), m(s.get("end", 1e9)) if s.get("end") else MAIN, s["l1"], s["l2"], cy=s.get("cy", 860))
    sfx.append((m(s["t"]) + 0.12, "tampon", P.get("tampon_gain", 0.4)))   # impact quand le tampon se pose
for c in P.get("cards", []): sfx.append((m(c[0]) + 0.05, "pop", 0.35))
for t0, t1, text, size in BEHIND: sfx.append((t0 + 0.25, "whoosh", 0.28))
for t, kind, g in P.get("sfx", []): sfx.append((m(t), kind, g))      # bruitages en plus, demandés par le plan
if END_CARD:
    e0 = MAIN
    a.text(e0 + 0.4, TOTAL, 540, 840, EC["title"], style="Big", size=EC.get("size", 104), fadein=0.5, fadeout=0.4, slide=30)
    a.rect(e0 + 1.0, TOTAL, 500, 920, 80, 8, color=C["accent"], fadein=0.4, fadeout=0.4)
    if EC.get("sub"): a.text(e0 + 1.2, TOTAL, 540, 1020, EC["sub"], style="Lt", size=70, color=C["accent"], fadein=0.5, fadeout=0.4, slide=30)
    for k, ln in enumerate(EC.get("lines", [])):
        a.text(e0 + 2.0 + 0.2 * k, TOTAL, 540, 1230 + 62 * k, ln, style="Small", size=46, fadein=0.5, fadeout=0.4)
if hasattr(plan, "extra"): plan.extra(a, m, MAIN, TOTAL)    # événements libres définis dans le plan
ASS = f"{OUTDIR}/overlay.ass"; a.write(ASS)
JOURNAL = []                                                # repères des bruitages, pour oreilles.py synchro
write_wav(f"{OUTDIR}/sfx.wav", build_sfx_track(sfx, TOTAL, journal=JOURNAL))
write_journal(f"{OUTDIR}/bruitages.json", JOURNAL, "build.py")
Image.new("RGBA", (W, 7), rgb(C["accent"]) + (235,)).save(f"{OUTDIR}/bar.png")
json.dump({"behind": BEHIND, "main": MAIN, "total": TOTAL}, open(f"{OUTDIR}/events.json", "w"), indent=1)
print("overlay.ass écrit,", len(a.ev), "événements ; MAIN", round(MAIN, 2), "TOTAL", round(TOTAL, 2))
if stage == "ass": sys.exit(0)

# ---------------- assemblage ffmpeg
inputs, fc = [], []
if BASE_V:
    inputs += ["-i", BASE_V]; fc.append("[0:v]format=yuv420p[v0]")
else:
    inputs += ["-i", P["source"]]
    fc.append(f"[0:v]trim=0:{MAIN},setpts=PTS-STARTPTS,format=yuv420p[vsrc]")
n_b = len(BEHIND)
for i in range(n_b): inputs += ["-i", f"{OUTDIR}/behind_{i}.mp4"]
idx = 1 + n_b
cur = "v0" if BASE_V else "vsrc"
if not BASE_V and END_CARD:
    c = EC.get("color", C["fond"])
    inputs += ["-f", "lavfi", "-i", f"color=c=0x{c}:s={W}x{H}:r={FPS}:d={END_CARD}"]
    fc.append(f"[{idx}:v]format=yuv420p[ec]"); fc.append(f"[vsrc][ec]concat=n=2:v=1:a=0[v0]"); cur = "v0"; idx += 1
for i, (t0, t1, text, size) in enumerate(BEHIND):
    fc.append(f"[{1 + i}:v]setpts=PTS+{t0}/TB[b{i}]")
    fc.append(f"[{cur}][b{i}]overlay=0:0:enable='between(t,{t0},{t1 - 0.02})':eof_action=pass[v{i + 1}]"); cur = f"v{i + 1}"
if P.get("progress_bar"):
    inputs += ["-loop", "1", "-framerate", str(FPS), "-i", f"{OUTDIR}/bar.png"]
    fc.append(f"[{idx}:v]format=rgba[bar]"); idx += 1
    fc.append(f"[{cur}][bar]overlay=x='-W+W*t/{MAIN:.3f}':y=0:enable='lt(t,{MAIN:.3f})':eof_action=pass:shortest=0[vb]"); cur = "vb"
fc.append(f"[{cur}]ass={ASS}:fontsdir={FONTS_DIR_ASS}[vout]")
inputs += ["-i", f"{OUTDIR}/sfx.wav"]; idx_sfx = idx; idx += 1
if BASE_A:
    inputs += ["-i", BASE_A]
    fc.append(f"[{idx}:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a0]")
else:
    fc.append(f"[0:a]atrim=0:{MAIN},asetpts=PTS-STARTPTS,apad=whole_dur={TOTAL},loudnorm=I=-14:TP=-1.5:LRA=11,"
              f"aresample=48000,aformat=channel_layouts=stereo[a0]")
fc.append(f"[a0][{idx_sfx}:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.94:level=false[aout]")
tmp = f"{OUTDIR}/render.mp4"; OUT = f"{WD}/{P.get('output', P.get('name', 'montage'))}.mp4"
cmd = ["ffmpeg", "-y", "-v", "error", "-stats"] + inputs + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
       "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", "48000", "-flags:a", "+bitexact", "-movflags", "+faststart",
       "-map_metadata", "-1",
       "-t", f"{TOTAL:.3f}", tmp]
subprocess.run(cmd, check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c", "copy", "-map_metadata", "-1", "-map_metadata:s:v", "-1",
                "-map_metadata:s:a", "-1", "-bsf:v", "filter_units=remove_types=6", "-fflags", "+bitexact", "-flags", "+bitexact",
                "-movflags", "+faststart", OUT], check=True)
os.remove(tmp)
write_journal(os.path.splitext(OUT)[0] + ".bruitages.json", JOURNAL, "build.py")
print("fini ->", OUT)
