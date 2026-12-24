"""Story Instagram d'un jour de match, à la charte de la série : des plans pris dans les rushs (téléphone, HDR ou non), une phrase
dite en selfie posée au mot près, ses mots en sous-titres et en pastilles, puis un carton de fin sur le dernier plan flouté
(étiquette de la série, lignes Anton, horaires en pastilles, lieu). Tiré de teaser.py, qui reste l'outil du teaser d'un épisode.
Usage : python3 story.py ep/story.py [textes]
  ep/story.py donne SORTIE, PLANS (comme teaser.py : dict(fichier=..., a=..., dur=..., v=dict(z, z1, cx, cy), vitesse=...)),
  SON (extraits posés à la main : dict(fichier, a, dur, t, niveau ou gain, fondu)), ETIQUETTE (texte de l'étiquette du haut),
  PASTILLES [(t, durée, texte, couleur, y)], SOUS_TITRES_MOTS [(mot, début, fin)] en temps de la story, Y_SOUS_TITRES,
  FIN [(ligne, taille Anton)], INFOS [(pastille, couleur, texte)], LIEU [textes séparés par un point dessiné], FIN_DUR,
  ZONE_STICKER (x0, y0, x1, y1) laissée libre pour le sticker mention, SOUS_CARTON (baisse du son sous le carton, dB), SFX.
  textes : écrit seulement textes_story.txt, la liste des textes incrustés, à relire avant le rendu.
Sorties dans le dossier du plan : SORTIE.mp4, SORTIE.bruitages.json et story/planche.jpg (pointillés : place du sticker)."""
import sys, os, re, json, subprocess, wave, importlib.util
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import charte as C
from charte import W, H, FPS
from vidlib import Ass, col, alpha, rrect, build_sfx_track
from captions import cards

spec = importlib.util.spec_from_file_location("story_plan", sys.argv[1]); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
OUTDIR = f"{WD}/story"; os.makedirs(OUTDIR, exist_ok=True)

ETIQUETTE = getattr(T, "ETIQUETTE", "JOUR DE MATCH")
FIN = getattr(T, "FIN", [("ALLEZ", 150), ("L'ÉQUIPE !", 250)])
INFOS = getattr(T, "INFOS", [])
LIEU = getattr(T, "LIEU", [])
FIN_DUR = getattr(T, "FIN_DUR", 4.2)
PASTILLES = getattr(T, "PASTILLES", [])
MOTS = getattr(T, "SOUS_TITRES_MOTS", [])
Y_ST = getattr(T, "Y_SOUS_TITRES", 1320)
POUSSEE = 0.05
MARGE = 1.10
W2, H2 = int(W * MARGE) // 2 * 2, int(H * MARGE) // 2 * 2
Y_ETIQUETTE = 300
BANDE_SON = getattr(T, "SON", None)
ZONE_STICKER = getattr(T, "ZONE_STICKER", (220, 1440, 860, 1560))
HAUT, BAS = 250, 1580                            # Instagram couvre le haut et le bas d'une story : rien d'important au-delà
NAT = -23.0
SOUS_CARTON = getattr(T, "SOUS_CARTON", -6.0)
CIBLE_LUFS = -14.0
SR = 48000
VF_HDR = ("zscale=w={w}:h={h}:filter=lanczos:t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
          "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def source(p):
    return p["fichier"] if os.path.isabs(p["fichier"]) else os.path.join(WD, p["fichier"])


def sonde(path):
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,color_transfer:stream_side_data=rotation", "-of", "json", path],
                                  capture_output=True, text=True).stdout)["streams"][0]
    rot = next((abs(int(float(d["rotation"]))) for d in r.get("side_data_list", []) if "rotation" in d), 0)
    w, h = (r["height"], r["width"]) if rot in (90, 270) else (r["width"], r["height"])
    return w, h, r.get("color_transfer") in ("arib-std-b67", "smpte2084")


PLANS, f0 = [], 0
for p in T.PLANS:
    p = dict(p); v = dict(p.get("v", {})); vit = p.get("vitesse", 1.0)
    z = v.get("z", 1.0); z1 = v.get("z1", z + POUSSEE)
    pre = max(1.0, max(z, z1) / MARGE)
    p.update(n=int(round(p["dur"] * FPS)), f0=f0, pre=pre, zr0=z / pre, zr1=z1 / pre, cx=v.get("cx", 0.5), cy=v.get("cy", 0.5), vit=vit)
    assert min(p["zr0"], p["zr1"]) >= 1.0 - 1e-6, f"zoom inférieur à 1 : {p}"
    PLANS.append(p); f0 += p["n"]
TOTAL_F = f0; TOTAL = TOTAL_F / FPS
F_FIN = TOTAL_F - int(round(FIN_DUR * FPS)); T_FIN = F_FIN / FPS
assert PLANS[-1]["dur"] >= FIN_DUR + 0.4, "le dernier plan doit durer au moins 0,4 s de plus que le carton de fin"
TEXTES = ([ETIQUETTE] + [p[2].replace("\n", " ") for p in PASTILLES] + [" ".join(m[0] for m in MOTS)] + [t for t, _ in FIN]
          + [x for i in INFOS for x in (i[0], i[2])] + list(LIEU))
open(f"{WD}/textes_story.txt", "w", encoding="utf-8").write("\n".join(t for t in TEXTES if t) + "\n")
if len(sys.argv) > 2 and sys.argv[2] == "textes":
    print("\n".join(TEXTES)); sys.exit(0)


def lecture(p):
    S = source(p); sw, sh, hdr = sonde(S)
    bw, bh = min(sw, int(sh * W / H)), min(sh, int(sw * H / W))
    cw, ch = int(bw / p["pre"]) // 2 * 2, int(bh / p["pre"]) // 2 * 2
    chain = ([f"setpts=PTS/{p['vit']}"] if p["vit"] != 1.0 else []) + [f"fps={FPS}"]
    if (cw, ch) != (sw, sh): chain.append(f"crop={cw}:{ch}:{int((sw - cw) * p['cx'])}:{int((sh - ch) * p['cy'])}")
    lut = p.get("lut")
    if lut and hdr:
        chain.append(f"zscale=w={W2}:h={H2}:filter=lanczos,format=gbrp16le,lut3d=file={lut}:interp=tetrahedral,"
                     "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p")
    else:
        chain.append(VF_HDR.format(w=W2, h=H2) if hdr else
                     f"scale={W2}:{H2}:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709,format=yuv420p")
    if p.get("eq"): chain.append(p["eq"])                     # retouche légère d'un plan (exposition, saturation)
    chain.append("scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24")
    return ["ffmpeg", "-v", "error", "-ss", f"{max(0, p['a']):.4f}", "-t", f"{p['n'] / FPS * p['vit'] + 0.6:.3f}", "-i", S, "-an",
            "-vf", ",".join(chain), "-frames:v", str(p["n"]), "-f", "rawvideo", "-"]


def image(sortie):
    import cv2
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "12", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    encre = np.array(C.rgb(C.ENCRE), np.float32); f = 0
    for k, p in enumerate(PLANS):
        dec = subprocess.Popen(lecture(p), stdout=subprocess.PIPE)
        last = None
        for i in range(p["n"]):
            buf = dec.stdout.read(W2 * H2 * 3)
            if len(buf) == W2 * H2 * 3: last = np.frombuffer(buf, np.uint8).reshape(H2, W2, 3)
            assert last is not None, f"plan {k + 1} vide : {p}"
            if len(buf) != W2 * H2 * 3 and i < p["n"] - 2: raise SystemExit(f"plan {k + 1} trop court ({i} images sur {p['n']}) : {p}")
            fr = last
            z = p["zr0"] + (p["zr1"] - p["zr0"]) * i / max(1, p["n"] - 1)
            s = z * W / W2; x0 = W2 * p["cx"] * (1 - 1 / z); y0 = H2 * p["cy"] * (1 - 1 / z)
            M = np.float32([[s, 0, s * (0.5 - x0) - 0.5], [0, s, s * (0.5 - y0) - 0.5]])
            out = cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
            beta = lisse((f - F_FIN) / (0.45 * FPS))
            if beta > 0:
                o = out.astype(np.float32)
                fl = cv2.GaussianBlur(cv2.resize(o, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6.0)
                o = o * (1 - beta) + cv2.resize(fl, (W, H), interpolation=cv2.INTER_CUBIC) * beta
                out = np.clip(o * (1 - 0.52 * beta) + encre * (0.52 * beta) + 0.5, 0, 255).astype(np.uint8)
            enc.stdin.write(out.tobytes()); f += 1
        dec.stdout.close(); dec.wait()
        print(f"  plan {k + 1}/{len(PLANS)} : {os.path.basename(p['fichier'])} @{p['a']:.2f}, {p['n']} images", flush=True)
    enc.stdin.close(); enc.wait()


def actif_db(x):
    m = x.mean(1); k = len(m) // 960
    if k < 3: return -90.0
    db = 20 * np.log10(np.sqrt((m[:k * 960].reshape(k, 960) ** 2).mean(1) + 1e-12))
    act = db[db > np.percentile(db, 95) - 18]
    return float(10 * np.log10(np.mean(10 ** (act / 10))))


def extrait(S, a, dur, filtre=None):
    af = f"atrim=0:{dur + 0.05:.4f}" + (f",{filtre}" if filtre else "")      # filtre : par exemple un compresseur sur la voix
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, a):.4f}", "-i", S, "-vn", "-ac", "2", "-ar", str(SR),
                          "-af", af, "-f", "f32le", "-"], capture_output=True).stdout
    n = int(round(dur * SR)); x = np.frombuffer(raw, np.float32).reshape(-1, 2)[:n].copy()
    return x if len(x) == n else np.concatenate([x, np.zeros((n - len(x), 2), np.float32)])


def son_pose():
    out = np.zeros((int(round(TOTAL * SR)), 2), np.float32); info = []
    for c in BANDE_SON:
        x = extrait(source(c), c["a"], c["dur"], c.get("filtre")); lvl = actif_db(x)
        if lvl < -80: info.append("muet"); continue
        g = c["gain"] if "gain" in c else float(np.clip(c.get("niveau", NAT) - lvl, -30, 24)); fi, fo = c.get("fondu", (0.03, 0.15))
        ki, ko = max(1, int(fi * SR)), max(1, int(fo * SR)); x[:ki] *= np.linspace(0, 1, ki, dtype=np.float32)[:, None]
        x[-ko:] *= np.linspace(1, 0, ko, dtype=np.float32)[:, None]
        i0 = int(round(c["t"] * SR)); n = min(len(x), len(out) - i0)
        out[i0:i0 + n] += x[:n] * 10 ** (g / 20); info.append(f"{c['t']:.2f} s : {lvl:.0f} dB, gain {g:+.0f}")
    i = int(T_FIN * SR); k = int(0.5 * SR)                                # sous le carton de fin : un peu plus bas, puis fondu
    env = np.ones(len(out), np.float32); bas = 10 ** (SOUS_CARTON / 20)
    env[i:i + k] = np.linspace(1, bas, k); env[i + k:] = bas
    q = int(0.8 * SR); env[-q:] *= np.linspace(1, 0, q)
    print("  son posé :", " | ".join(info))
    return out * env[:, None]


def lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    v = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    return float(v[-1]) if v else -70.0


def ecrire_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ------------------------------------------------------------------ l'habillage
a = C.installer(Ass())
C.etiquette(a, 0.15, TOTAL + 1, 540, Y_ETIQUETTE, ETIQUETTE, size=44, an=8, padx=30, pady=15, fi=0.2, fo=0.2, layer=4)
SFX = []
for pa in PASTILLES:                                     # (t, durée, texte, couleur, y[, gain du pop])
    pt, pd, texte, couleur, py = pa[:5]
    C.pastille(a, pt, pd, texte, 540, py, couleur=couleur); SFX.append((pt, "pop", pa[5] if len(pa) > 5 else 0.26))

# sous-titres au mot près : cartes de quatre mots au plus, mot courant en vert (dessin de teaser.py et des épisodes)
mots = [dict(w=w, s=s, e=e) for (w, s, e) in MOTS]
cartes = cards(mots)
for k, carte in enumerate(cartes):
    limite = cartes[k + 1][0]["s"] - 0.02 if k + 1 < len(cartes) else getattr(T, "SOUS_TITRES_FIN", 1e9)   # jamais sur le plan suivant
    lignes, cur = [], []
    for w in carte:
        if cur and C.larg(" ".join(cur + [w["w"]]), C.P_XB, 58) > 860: lignes.append(cur); cur = [w["w"]]
        else: cur.append(w["w"])
    lignes.append(cur)
    for j, w in enumerate(carte):
        fin_mot = carte[j + 1]["s"] if j + 1 < len(carte) else min(carte[-1]["e"] + 0.25, limite)
        parts, idx = [], 0
        for ln in lignes:
            seg = []
            for mot in ln:
                seg.append(f"{{\\1c{col(C.COULEUR_2)}}}{mot}{{\\1c{col(C.BLANC)}}}" if idx == j else mot); idx += 1
            parts.append(" ".join(seg))
        pop = "\\fscx94\\fscy94\\t(0,90,\\fscx100\\fscy100)" if j == 0 else ""
        a.ev.append((7, w["s"], fin_mot, "Cap", f"{{\\an5\\pos(540,{Y_ST})\\fs{C.fs(C.P_XB, 58)}\\3c{col(C.ENCRE)}\\bord6\\shad3\\4c{col(C.ENCRE)}\\4a&H60&{pop}}}"
                                          + "\\N".join(parts)))

# carton de fin : lignes Anton (gabarit du titre), puis les horaires en pastilles et le lieu
t0 = T_FIN + 0.10; yy = Y_ETIQUETTE + 150; T_LIGNES = []; bas = yy
for i, (texte, size) in enumerate(FIN):
    while C.larg(texte, C.ANTON, size) > 960: size -= 6
    pop = "\\fscx70\\fscy70\\t(0,140,\\fscx104\\fscy104)\\t(140,230,\\fscx100\\fscy100)"
    T_LIGNES.append(t0 + 0.16 + 0.22 * i)
    a.ev.append((5, T_LIGNES[-1], TOTAL + 1, "Anton", f"{{\\an8\\pos(540,{yy})\\fs{C.fs(C.ANTON, size)}\\1c{col(C.BLANC)}\\3c{col(C.ENCRE)}\\bord3\\shad6\\4c{col(C.ENCRE)}"
                                                      f"\\4a&H60&\\fad(60,0){pop}}}{texte}"))
    bas = yy + int(1.42 * size); yy += int(size * 1.12)
T_INFOS = []
y_row = bas + 40; RS = getattr(T, "TAILLE_INFOS", 50); PADX = 22
WP = max([C.larg(pil, C.P_XB, RS) + 2 * PADX for pil, _, _ in INFOS] or [0])          # même largeur de pastille pour toutes les lignes
TOT = max([WP + 18 + C.larg(texte, C.P_B, RS) for _, _, texte in INFOS] or [0])
for i, (pil, couleur, texte) in enumerate(INFOS):
    ti = (T_LIGNES[-1] if T_LIGNES else t0) + 0.40 + 0.22 * i; T_INFOS.append(ti)
    hp = int(RS * 1.05) + 2 * 12; wp = WP
    x0 = 540 - TOT // 2; yc = y_row + hp // 2
    mv = lambda x, y, an: f"\\an{an}\\move({x},{y + 26},{x},{y},0,200)\\fad(120,0)"
    a.ev.append((5, ti, TOTAL + 1, "Draw", f"{{{mv(x0, y_row, 7)}\\1c{col(couleur)}\\bord0\\shad3\\4c&H000000&\\4a&HB0&\\p1}}{rrect(wp, hp, hp // 2)}{{\\p0}}"))
    a.ev.append((6, ti, TOTAL + 1, "PopX", f"{{{mv(x0 + wp // 2, yc, 5)}\\fs{C.fs(C.P_XB, RS)}\\1c{col(C.ENCRE)}\\bord0\\shad0}}{pil}"))
    a.ev.append((6, ti, TOTAL + 1, "PopB", f"{{{mv(x0 + wp + 18, yc, 4)}\\fs{C.fs(C.P_B, RS)}\\b1\\1c{col(C.BLANC)}\\bord0\\shad3\\4c{col(C.ENCRE)}\\4a&H50&}}{texte}"))
    y_row += hp + 18
if LIEU:
    LS, SP, GAP = 32, 3, 22
    larg_l = [C.larg(t, C.P_SB, LS) + SP * len(t) for t in LIEU]; tot = sum(larg_l) + (len(LIEU) - 1) * (2 * GAP + 10)
    x = 540 - tot // 2; yc = y_row + 26; tl = (T_INFOS[-1] if T_INFOS else t0) + 0.30
    for j, (t, wl) in enumerate(zip(LIEU, larg_l)):
        a.ev.append((6, tl, TOTAL + 1, "PopSB", f"{{\\an4\\pos({x},{yc})\\fs{C.fs(C.P_SB, LS)}\\fsp{SP}\\1c{col(C.CREME)}\\bord0\\shad2\\4c{col(C.ENCRE)}\\4a&H60&\\fad(200,0)}}{t}"))
        x += wl
        if j + 1 < len(LIEU):
            a.ev.append((6, tl, TOTAL + 1, "Draw", f"{{\\an7\\pos({x + GAP},{yc - 5})\\1c{col(C.COULEUR_2)}\\bord0\\shad0\\fad(200,0)\\p1}}{C.cercle(10)}{{\\p0}}"))
            x += 2 * GAP + 10
    y_row = yc + 26
assert y_row + 20 <= ZONE_STICKER[1], f"le carton de fin déborde sur la place du sticker ({y_row})"
C.compenser_ass(a)                                           # couleurs de la charte justes à l'image (voir charte.pour_ass)
ASS = f"{OUTDIR}/overlay.ass"; a.write(ASS)
SFX += [(T_FIN + 0.02, "whoosh", 0.24)] + [(t, "pop", 0.24) for t in T_LIGNES] + [(t, "pop", 0.16) for t in T_INFOS] + list(getattr(T, "SFX", []))

# ------------------------------------------------------------------ le rendu
print(f"story : {len(PLANS)} plans, {TOTAL:.2f} s, carton de fin à {T_FIN:.2f} s")
BASE = f"{OUTDIR}/base.mp4"
if not (len(sys.argv) > 2 and sys.argv[2] == "reprise" and os.path.exists(BASE)): image(BASE)
JOURNAL = []
mix = son_pose() + build_sfx_track(SFX, TOTAL, journal=JOURNAL)[:int(round(TOTAL * SR))].astype(np.float32) / 32767.0
mix *= min(1.0, 0.97 / (float(np.abs(mix).max()) + 1e-9))
ecrire_wav(f"{OUTDIR}/mix.wav", mix)
PLAFOND = 0.84
crete = 20 * np.log10(float(np.abs(mix).max()) + 1e-9); sonie0 = lufs(f"{OUTDIR}/mix.wav")
g_max = min(18.0, 20 * np.log10(PLAFOND) - crete + getattr(T, "RABOT", 4.0))   # le limiteur ne rabote jamais une crête de plus de RABOT dB
g = CIBLE_LUFS - sonie0
for _ in range(3):
    g = float(np.clip(g, -12, g_max))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{OUTDIR}/mix.wav", "-af", f"volume={g:.2f}dB,alimiter=limit={PLAFOND}:level=false,aresample={SR}",
                    "-c:a", "pcm_s16le", f"{OUTDIR}/son.wav"], check=True)
    ecart = CIBLE_LUFS - lufs(f"{OUTDIR}/son.wav")
    if abs(ecart) < 0.4 or g >= g_max: break
    g += ecart
print(f"  sonie : mixage à {sonie0:.1f} LUFS, crêtes à {crete:+.1f} dB, gain {g:+.1f} dB (plafond {g_max:+.1f})")
OUT = f"{WD}/{getattr(T, 'SORTIE', 'Story')}.mp4"; tmp = f"{OUTDIR}/rendu.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", BASE, "-i", f"{OUTDIR}/son.wav", "-filter_complex",
                f"[0:v]ass={ASS}:fontsdir={C.FONTS}[v];[1:a]aresample={SR}[s]", "-map", "[v]", "-map", "[s]",
                "-c:v", "libx264", "-preset", "fast", "-crf", str(getattr(T, "CRF", 18)), "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", str(SR), "-flags:a", "+bitexact",
                "-movflags", "+faststart", "-map_metadata", "-1", "-t", f"{TOTAL:.3f}", tmp], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c", "copy", "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1",
                "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-fflags", "+bitexact", "-flags", "+bitexact", "-movflags", "+faststart", OUT], check=True)
os.remove(tmp)
from vidlib import write_journal
write_journal(OUT[:-4] + ".bruitages.json", JOURNAL, "story")

# ------------------------------------------------------------------ la planche de contrôle
temps = getattr(T, "PLANCHE", [0.6] + [p["f0"] / FPS + min(0.5, p["dur"] / 2) for p in PLANS[1:]] + [T_FIN + 1.6, TOTAL - 0.1])
tw, th = 360, 640; pl = Image.new("RGB", (len(temps) * tw, th), "black"); d = ImageDraw.Draw(pl); e = tw / W
for i, t in enumerate(sorted(temps)):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", OUT, "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    x = i * tw; pl.paste(Image.frombytes("RGB", (tw, th), raw), (x, 0))
    for yl in (HAUT, BAS): d.line((x, yl * e, x + tw, yl * e), fill=(255, 220, 0), width=1)
    x0, y0, x1, y1 = [c * e for c in ZONE_STICKER]
    for u in range(int(x0), int(x1), 12): d.line((x + u, y0, x + u + 6, y0), fill="white"); d.line((x + u, y1, x + u + 6, y1), fill="white")
    for u in range(int(y0), int(y1), 12): d.line((x + x0, u, x + x0, u + 6), fill="white"); d.line((x + x1, u, x + x1, u + 6), fill="white")
    d.rectangle((x, th - 14, x + 60, th), fill="black"); d.text((x + 3, th - 13), f"{t:.2f}s", fill="yellow")
pl.save(f"{OUTDIR}/planche.jpg", quality=90)
print(f"fini -> {OUT} ({os.path.getsize(OUT) / 1e6:.1f} Mo, {lufs(OUT):.1f} LUFS), planche {OUTDIR}/planche.jpg")
