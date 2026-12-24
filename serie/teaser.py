"""Teaser d'un épisode de série : une story verticale de huit secondes, à publier avant la sortie.
Trois ou quatre plans d'action pris dans les rushs, donc sans sous-titres ni habillage, et sans dévoiler le sujet. Une accroche en
pastilles, puis le dernier plan continue, se floute et laisse la place au carton de fin (serie.json, « teaser »). Un sticker Instagram reste affiché
pendant toute la story : la place du compte à rebours, sous le milieu de l'image, ne reçoit donc aucun texte du début à la fin.
Usage : python3 teaser.py ep/teaser.py [textes]
  ep/teaser.py donne SORTIE (nom du fichier), PLANS (les plans, dans l'ordre) et ACCROCHE (une ou deux lignes séparées par \\n) :
  voir exemple/teaser.py. Un plan : dict(clip="120000", a=12.0, dur=1.5) pour un rush du téléphone, ou
  dict(fichier="/chemin/source_edit.mov", a=12.0, dur=1.5) pour une vidéo déjà convertie. En option : v=dict(z=1.0, z1=1.05, cx=0.5,
  cy=0.5) pour le cadre et la poussée de zoom, vitesse=0.5 pour un ralenti (les rushs sont à 60 images par seconde), gain=-6 pour
  baisser le son du plan, son=False pour le couper. Le dernier plan dure au moins 3,2 s : il porte le carton de fin.
  Réglages en option dans le même fichier : Y_ACCROCHE (centre des pastilles, 1060 par défaut), T_ACCROCHE, ACCROCHE_DUR, FIN_DUR (durée du
  carton de fin), SFX (bruitages en plus : instant, rôle, gain), CRF.
  FIN = [] : pas de carton de fin (ni flou, ni whoosh, ni pops) ; la fin est alors dans les plans, ou dans extra(a, TOTAL), une fonction
  du même fichier qui ajoute ses propres événements ASS à l'habillage (une flèche « LA SUITE DEMAIN » sur un arrêt sur image, par
  exemple) ; ses textes vont dans TEXTES_EXTRA, avec les autres textes à relire.
  Quand les rushs n'existent plus et qu'il ne reste que le montage final, déjà habillé : FENETRE = (x, y, largeur, hauteur) fait
  passer les plans dans une fenêtre aux coins ronds, posée sur leur propre image floutée. Cadrer chaque plan avec v=dict(cy=...) pour
  ne montrer que la bande de l'image sans sous-titres, chapitre ni barre. SON = [dict(fichier=..., a=..., dur=..., t=...)] pose alors
  le son à la main (t : instant dans le teaser ; niveau ou gain en option), à la place du son des plans. SOUS_TITRES = [(début, fin, texte, y)]
  écrit une phrase dite dans le teaser, au style des sous-titres de la série.
  textes : écrit seulement textes_teaser.txt, la liste des textes incrustés, à relire avant le rendu.
Sorties dans le dossier du plan : SORTIE.mp4 et teaser/planche.jpg. Sur la planche, le cadre en pointillés montre la place du
sticker ; il n'est pas dans la vidéo."""
import sys, os, re, json, subprocess, wave, importlib.util
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import charte as C
from charte import W, H, FPS
from vidlib import Ass, col, build_sfx_track

spec = importlib.util.spec_from_file_location("teaser_plan", sys.argv[1]); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
OUTDIR = f"{WD}/teaser"; os.makedirs(OUTDIR, exist_ok=True)

# ------------------------------------------------------------------ ce qui ne change pas d'un teaser à l'autre
SERIE = C.NOM_SERIE
FIN = getattr(T, "FIN", [tuple(l) for l in C.REGLAGES.get("teaser", {}).get("fin", [("RENDEZ-VOUS", 150), ("BIENTÔT", 300)])])   # gabarit du titre d'ouverture ; [] : pas de carton
ACCROCHE = getattr(T, "ACCROCHE", C.REGLAGES.get("teaser", {}).get("accroche", "NOUVEL\nÉPISODE"))
FIN_DUR = getattr(T, "FIN_DUR", 2.8) if FIN else 0.0      # durée du carton de fin
POUSSEE = 0.05                                   # zoom avant de chaque plan, sur sa durée
MARGE = 1.10                                     # les plans sont lus 10 % plus grands : la poussée ne grossit jamais un pixel
FENETRE = getattr(T, "FENETRE", None)            # (x, y, largeur, hauteur) : les plans dans une fenêtre, pour une source déjà habillée
AW, AH = (FENETRE[2], FENETRE[3]) if FENETRE else (W, H)                 # taille de l'image des plans
W2, H2 = int(AW * MARGE) // 2 * 2, int(AH * MARGE) // 2 * 2
Y_ETIQUETTE = 300
Y_ACCROCHE = getattr(T, "Y_ACCROCHE", FENETRE[1] + FENETRE[3] - 160 if FENETRE else 1060)   # centre des pastilles, au-dessus du sticker
BANDE_SON = getattr(T, "SON", None)              # sons posés à la main, à la place du son des plans
SOUS_TITRES = getattr(T, "SOUS_TITRES", [])      # (début, fin, texte, y) : une phrase dite dans le teaser
ZONE_STICKER = (180, 1230, 900, 1530)            # place du compte à rebours : aucun texte ici, d'un bout à l'autre
HAUT, BAS = 250, 1580                            # Instagram couvre le haut et le bas d'une story : rien d'important au-delà
NAT, SOUS_CARTON = -23.0, -9.0                   # niveau du son des plans (dB, parties actives), baisse sous le carton de fin
CIBLE_LUFS = -14.0
SR = 48000
VF_HDR = ("zscale=w={w}:h={h}:filter=lanczos:t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
          "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")          # la conversion d'assemble.py, à la taille de lecture


def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


# ------------------------------------------------------------------ les plans
def source(p):
    if "clip" in p:
        from rushs import src
        return src(p["clip"])
    return p["fichier"] if os.path.isabs(p["fichier"]) else os.path.join(WD, p["fichier"])


def sonde(path):
    """(largeur, hauteur) à l'affichage et vrai si l'image est en HDR"""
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
    pre = max(1.0, max(z, z1) / MARGE)             # recadrage fait à la lecture, dans l'image d'origine
    p.update(n=int(round(p["dur"] * FPS)), f0=f0, pre=pre, zr0=z / pre, zr1=z1 / pre, cx=v.get("cx", 0.5), cy=v.get("cy", 0.5), vit=vit)
    assert min(p["zr0"], p["zr1"]) >= 1.0 - 1e-6, f"zoom inférieur à 1 : {p}"
    PLANS.append(p); f0 += p["n"]
TOTAL_F = f0; TOTAL = TOTAL_F / FPS
F_FIN = TOTAL_F - int(round(FIN_DUR * FPS)); T_FIN = F_FIN / FPS
assert FENETRE or not FIN or PLANS[-1]["dur"] >= FIN_DUR + 0.4, "le dernier plan doit durer au moins 0,4 s de plus que le carton de fin"
if not 6.5 <= TOTAL <= 9.5: print(f"attention : le teaser dure {TOTAL:.1f} s, la cible est de 8 s")
TEXTES = [SERIE] + ACCROCHE.split("\n") + [t for t, _ in FIN] + [st[2] for st in SOUS_TITRES] + list(getattr(T, "TEXTES_EXTRA", []))
open(f"{WD}/textes_teaser.txt", "w", encoding="utf-8").write("\n".join(TEXTES) + "\n")
if len(sys.argv) > 2 and sys.argv[2] == "textes":
    print("\n".join(TEXTES)); sys.exit(0)


def lecture(p):
    """commande ffmpeg qui sort les images du plan, en RGB, à la taille de lecture"""
    S = source(p); sw, sh, hdr = sonde(S)
    bw, bh = min(sw, int(sh * AW / AH)), min(sh, int(sw * AH / AW))       # plus grande fenêtre au format de l'image des plans
    cw, ch = int(bw / p["pre"]) // 2 * 2, int(bh / p["pre"]) // 2 * 2
    chain = ([f"setpts=PTS/{p['vit']}"] if p["vit"] != 1.0 else []) + [f"fps={FPS}"]
    if (cw, ch) != (sw, sh): chain.append(f"crop={cw}:{ch}:{int((sw - cw) * p['cx'])}:{int((sh - ch) * p['cy'])}")
    lut = p.get("lut") or getattr(T, "LUTS", {}).get(p.get("clip"))       # table de couleur du rush (voir assemble.py), s'il y en a une
    if lut and hdr:
        chain.append(f"zscale=w={W2}:h={H2}:filter=lanczos,format=gbrp16le,lut3d=file={lut}:interp=tetrahedral,"
                     "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p")
    else:
        chain.append(VF_HDR.format(w=W2, h=H2) if hdr else
                     f"scale={W2}:{H2}:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709,format=yuv420p")
    chain.append("scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24")
    return ["ffmpeg", "-v", "error", "-ss", f"{max(0, p['a']):.4f}", "-t", f"{p['n'] / FPS * p['vit'] + 0.6:.3f}", "-i", S, "-an",
            "-vf", ",".join(chain), "-frames:v", str(p["n"]), "-f", "rawvideo", "-"]


def image(sortie):
    """les plans bout à bout, avec la poussée de zoom, puis le flou et l'assombrissement sous le carton de fin"""
    import cv2
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "12", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    encre = np.array(C.rgb(C.ENCRE), np.float32); f = 0
    if FENETRE:
        fx, fy = FENETRE[0], FENETRE[1]
        m = Image.new("L", (AW * 2, AH * 2), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, AW * 2 - 1, AH * 2 - 1), radius=80, fill=255)
        masque = np.asarray(m.resize((AW, AH), Image.LANCZOS), np.float32)[..., None] / 255.0           # coins ronds
        om = np.zeros((H, W), np.float32); om[fy + 18:fy + 18 + AH, fx:fx + AW] = masque[..., 0]
        ombre = cv2.GaussianBlur(om, (0, 0), 24)[..., None] * 0.55                                      # ombre portée de la fenêtre
        e = max(W / AW, H / AH); gw, gh = int(AW * e) + 2, int(AH * e) + 2; gx, gy = (gw - W) // 2, (gh - H) // 2
    for k, p in enumerate(PLANS):
        dec = subprocess.Popen(lecture(p), stdout=subprocess.PIPE)
        for i in range(p["n"]):
            buf = dec.stdout.read(W2 * H2 * 3)
            assert len(buf) == W2 * H2 * 3, f"plan {k + 1} trop court dans sa source ({i} images lues sur {p['n']}) : {p}"
            fr = np.frombuffer(buf, np.uint8).reshape(H2, W2, 3)
            z = p["zr0"] + (p["zr1"] - p["zr0"]) * i / max(1, p["n"] - 1)
            s = z * AW / W2; x0 = W2 * p["cx"] * (1 - 1 / z); y0 = H2 * p["cy"] * (1 - 1 / z)
            M = np.float32([[s, 0, s * (0.5 - x0) - 0.5], [0, s, s * (0.5 - y0) - 0.5]])
            out = cv2.warpAffine(fr, M, (AW, AH), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
            beta = lisse((f - F_FIN) / (0.45 * FPS)) if FIN else 0.0
            if FENETRE:                                                    # la fenêtre sur sa propre image floutée ; elle s'efface au carton de fin
                vue = out.astype(np.float32)
                petit = cv2.GaussianBlur(cv2.resize(vue, (AW // 5, AH // 5), interpolation=cv2.INTER_AREA), (0, 0), 5.0)
                o = cv2.resize(petit, (gw, gh), interpolation=cv2.INTER_CUBIC)[gy:gy + H, gx:gx + W]
                sombre = 0.45 + 0.10 * beta
                o = (o * (1 - sombre) + encre * sombre) * (1 - ombre * (1 - beta))
                al = masque * (1 - beta)
                o[fy:fy + AH, fx:fx + AW] = o[fy:fy + AH, fx:fx + AW] * (1 - al) + vue * al
                out = np.clip(o + 0.5, 0, 255).astype(np.uint8)
            elif beta > 0:                                                 # carton de fin : le plan continue, flou et plus sombre
                o = out.astype(np.float32)
                fl = cv2.GaussianBlur(cv2.resize(o, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6.0)
                o = o * (1 - beta) + cv2.resize(fl, (W, H), interpolation=cv2.INTER_CUBIC) * beta
                out = np.clip(o * (1 - 0.50 * beta) + encre * (0.50 * beta) + 0.5, 0, 255).astype(np.uint8)
            enc.stdin.write(out.tobytes()); f += 1
        dec.stdout.close(); dec.wait()
        print(f"  plan {k + 1}/{len(PLANS)} : {p.get('clip') or os.path.basename(p['fichier'])} @{p['a']:.2f}, {p['n']} images", flush=True)
    enc.stdin.close(); enc.wait()


# ------------------------------------------------------------------ le son
def actif_db(x):
    m = x.mean(1); k = len(m) // 960
    if k < 3: return -90.0
    db = 20 * np.log10(np.sqrt((m[:k * 960].reshape(k, 960) ** 2).mean(1) + 1e-12))
    act = db[db > np.percentile(db, 95) - 18]
    return float(10 * np.log10(np.mean(10 ** (act / 10))))


def extrait(S, a, dur):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, a):.4f}", "-t", f"{dur + 0.2:.3f}", "-i", S, "-vn", "-ac", "2", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True).stdout
    n = int(round(dur * SR)); x = np.frombuffer(raw, np.float32).reshape(-1, 2)[:n].copy()
    return x if len(x) == n else np.concatenate([x, np.zeros((n - len(x), 2), np.float32)])


def son_pose():
    """SON : des extraits posés à la main (une phrase, une ambiance), chacun ramené à son niveau, avec un fondu à l'entrée et à la sortie"""
    out = np.zeros((int(round(TOTAL * SR)), 2), np.float32); info = []
    for c in BANDE_SON:
        x = extrait(source(c), c["a"], c["dur"]); lvl = actif_db(x)
        if lvl < -80: info.append("muet"); continue
        g = c["gain"] if "gain" in c else float(np.clip(c.get("niveau", NAT) - lvl, -30, 24)); fi, fo = c.get("fondu", (0.03, 0.15))
        ki, ko = max(1, int(fi * SR)), max(1, int(fo * SR)); x[:ki] *= np.linspace(0, 1, ki, dtype=np.float32)[:, None]
        x[-ko:] *= np.linspace(1, 0, ko, dtype=np.float32)[:, None]
        i0 = int(round(c["t"] * SR)); n = min(len(x), len(out) - i0)
        out[i0:i0 + n] += x[:n] * 10 ** (g / 20); info.append(f"{c['t']:.2f} s : {lvl:.0f} dB, gain {g:+.0f}")
    q = int(0.3 * SR); out[-q:] *= np.linspace(1, 0, q, dtype=np.float32)[:, None]
    print("  son posé :", " | ".join(info))
    return out


def son_plans():
    out = np.zeros((int(round(TOTAL * SR)), 2), np.float32); info = []
    for p in PLANS:
        n = int(round(p["n"] / FPS * SR)); i0 = int(round(p["f0"] / FPS * SR))
        if p.get("son") is False or p["vit"] != 1.0: info.append("coupé"); continue      # pas de son sur un ralenti
        x = extrait(source(p), p["a"], n / SR); lvl = actif_db(x)
        if lvl < -80: info.append("muet"); continue
        g = float(np.clip(NAT - lvl + p.get("gain", 0.0), -30, 24))
        k = int(0.008 * SR); r = np.linspace(0, 1, k, dtype=np.float32)[:, None]; x[:k] *= r; x[-k:] *= r[::-1]
        out[i0:i0 + n] += x[:len(out) - i0] * 10 ** (g / 20); info.append(f"{lvl:.0f} dB, gain {g:+.0f}")
    i = int(T_FIN * SR); k = int(0.5 * SR)                                # sous le carton de fin : plus bas, puis fondu
    env = np.ones(len(out), np.float32); bas = 10 ** (SOUS_CARTON / 20)
    if FIN: env[i:i + k] = np.linspace(1, bas, k)[:len(env[i:i + k])]; env[i + k:] = bas
    q = int(0.6 * SR); env[-q:] *= np.linspace(1, 0, q)
    print("  son des plans :", " | ".join(info))
    return out * env[:, None]


def lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    v = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    return float(v[-1]) if v else -70.0


def ecrire_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


# ------------------------------------------------------------------ l'habillage
T_ACC = getattr(T, "T_ACCROCHE", 0.5)
a = C.installer(Ass())
C.etiquette(a, 0.15, TOTAL + 1, 540, Y_ETIQUETTE, SERIE, size=44, an=8, padx=30, pady=15, fi=0.2, fo=0.2, layer=4)   # reste jusqu'au bout
C.pastille(a, T_ACC, getattr(T, "ACCROCHE_DUR", min(2.4, T_FIN - T_ACC - 0.25)), ACCROCHE, 540, Y_ACCROCHE, couleur=C.COULEUR_2)
for k, (st0, st1, texte, sy) in enumerate(SOUS_TITRES):   # même dessin que les sous-titres de l'épisode : cartes de quatre mots, mot courant à la couleur 2
    from captions import distribute, cards
    limite = SOUS_TITRES[k + 1][0] - 0.02 if k + 1 < len(SOUS_TITRES) else 1e9          # une carte s'efface quand la suivante arrive
    for carte in cards(distribute(texte, st0, st1)):
        lignes, cur = [], []
        for w in carte:
            if cur and C.larg(" ".join(cur + [w["w"]]), C.P_XB, 58) > 860: lignes.append(cur); cur = [w["w"]]
            else: cur.append(w["w"])
        lignes.append(cur)
        for j, w in enumerate(carte):
            fin_mot = carte[j + 1]["s"] if j + 1 < len(carte) else min(carte[-1]["e"] + 0.25, st1 + 0.25, limite)
            parts, idx = [], 0
            for ln in lignes:
                seg = []
                for mot in ln:
                    seg.append(f"{{\\1c{col(C.COULEUR_2)}}}{mot}{{\\1c{col(C.BLANC)}}}" if idx == j else mot); idx += 1
                parts.append(" ".join(seg))
            pop = "\\fscx94\\fscy94\\t(0,90,\\fscx100\\fscy100)" if j == 0 else ""
            a.ev.append((7, w["s"], fin_mot, "Cap", f"{{\\an5\\pos(540,{sy})\\fs{C.fs(C.P_XB, 58)}\\3c{col(C.ENCRE)}\\bord6\\shad3\\4c{col(C.ENCRE)}\\4a&H60&{pop}}}"
                                              + "\\N".join(parts)))
t0 = T_FIN + 0.10                                 # les lignes du carton de fin : celles de charte.titre, sans l'étiquette (déjà à l'écran)
yy = Y_ETIQUETTE + 150; T_LIGNES = []            # ni le voile sombre (l'image est déjà assombrie)
for i, (texte, size) in enumerate(FIN):
    pop = "\\fscx70\\fscy70\\t(0,140,\\fscx104\\fscy104)\\t(140,230,\\fscx100\\fscy100)"
    T_LIGNES.append(t0 + 0.16 + 0.22 * i)
    a.ev.append((5, T_LIGNES[-1], TOTAL + 1, "Anton", f"{{\\an8\\pos(540,{yy})\\fs{C.fs(C.ANTON, size)}\\1c{col(C.BLANC)}\\3c{col(C.ENCRE)}\\bord3\\shad6\\4c{col(C.ENCRE)}"
                                                      f"\\4a&H60&\\fad(60,0){pop}}}{texte}"))
    bas = yy + int(1.42 * size); yy += int(size * 1.12)                  # Anton : le bas des capitales est à 1,42 corps du point d'ancrage
h_acc = int(96 * 1.46); bas_acc = Y_ACCROCHE + (int(h_acc * 0.94) * (len(ACCROCHE.split("\n")) - 1) + h_acc) // 2
assert not FIN or bas + 60 <= ZONE_STICKER[1], "le carton de fin déborde sur la place du sticker"
assert bas_acc + 20 <= ZONE_STICKER[1], "l'accroche déborde sur la place du sticker"
if hasattr(T, "extra"): T.extra(a, TOTAL)                    # habillage propre au teaser (sa zone : hors du sticker, entre HAUT et BAS)
C.compenser_ass(a)                                           # couleurs de la charte justes à l'image (voir charte.pour_ass)
ASS = f"{OUTDIR}/overlay.ass"; a.write(ASS)
SFX = [(T_ACC, "pop", 0.26)] + ([(T_FIN + 0.02, "whoosh", 0.24)] if FIN else []) + [(t, "pop", 0.24) for t in T_LIGNES] + list(getattr(T, "SFX", []))

# ------------------------------------------------------------------ le rendu
print(f"teaser : {len(PLANS)} plans, {TOTAL:.2f} s, " + (f"carton de fin à {T_FIN:.2f} s" if FIN else "sans carton de fin"))
BASE = f"{OUTDIR}/base.mp4"; image(BASE)
mix = (son_pose() if BANDE_SON is not None else son_plans()) + build_sfx_track(SFX, TOTAL)[:int(round(TOTAL * SR))].astype(np.float32) / 32767.0
mix *= min(1.0, 0.97 / (float(np.abs(mix).max()) + 1e-9))
ecrire_wav(f"{OUTDIR}/mix.wav", mix)
PLAFOND = 0.84                                                            # crêtes à -1,5 dB : l'encodage AAC en rajoute un peu
crete = 20 * np.log10(float(np.abs(mix).max()) + 1e-9); sonie0 = lufs(f"{OUTDIR}/mix.wav")
g_max = min(18.0, 20 * np.log10(PLAFOND) - crete + 4.0)                   # le limiteur ne rabote jamais une crête de plus de 4 dB
g = CIBLE_LUFS - sonie0
for _ in range(3):                                                        # sonie ramenée vers la cible : gain, limiteur, mesure, et on corrige
    g = float(np.clip(g, -12, g_max))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{OUTDIR}/mix.wav", "-af", f"volume={g:.2f}dB,alimiter=limit={PLAFOND}:level=false,aresample={SR}",
                    "-c:a", "pcm_s16le", f"{OUTDIR}/son.wav"], check=True)
    ecart = CIBLE_LUFS - lufs(f"{OUTDIR}/son.wav")
    if abs(ecart) < 0.4 or g >= g_max: break
    g += ecart
print(f"  sonie : mixage à {sonie0:.1f} LUFS, crêtes à {crete:+.1f} dB, gain {g:+.1f} dB (plafond {g_max:+.1f})")
OUT = f"{WD}/{getattr(T, 'SORTIE', 'Teaser')}.mp4"; tmp = f"{OUTDIR}/rendu.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", BASE, "-i", f"{OUTDIR}/son.wav", "-filter_complex",
                f"[0:v]ass={ASS}:fontsdir={C.FONTS}[v];[1:a]aresample={SR}[s]", "-map", "[v]", "-map", "[s]",
                "-c:v", "libx264", "-preset", "fast", "-crf", str(getattr(T, "CRF", 18)), "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", str(SR), "-flags:a", "+bitexact",
                "-movflags", "+faststart", "-map_metadata", "-1", "-t", f"{TOTAL:.3f}", tmp], check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c", "copy", "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1",
                "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-fflags", "+bitexact", "-flags", "+bitexact", "-movflags", "+faststart", OUT], check=True)
os.remove(tmp)

# ------------------------------------------------------------------ la planche de contrôle
temps = [0.3, T_ACC + 0.5] + [p["f0"] / FPS + 0.6 for p in PLANS[1:]] + ([T_FIN + 0.3, T_FIN + 1.2] if FIN else [TOTAL * 0.75]) + [TOTAL - 0.1]
temps = sorted({round(min(TOTAL - 0.05, t), 2) for t in temps + list(getattr(T, "PLANCHE", []))})   # PLANCHE : instants en plus à contrôler
tw, th = 360, 640; pl = Image.new("RGB", (len(temps) * tw, th), "black"); d = ImageDraw.Draw(pl); e = tw / W
for i, t in enumerate(sorted(temps)):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", OUT, "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    x = i * tw; pl.paste(Image.frombytes("RGB", (tw, th), raw), (x, 0))
    for yl in (HAUT, BAS): d.line((x, yl * e, x + tw, yl * e), fill=(255, 220, 0), width=1)          # limites de la zone visible d'une story
    x0, y0, x1, y1 = [c * e for c in ZONE_STICKER]                       # place du sticker, présent pendant toute la story
    for u in range(int(x0), int(x1), 12): d.line((x + u, y0, x + u + 6, y0), fill="white"); d.line((x + u, y1, x + u + 6, y1), fill="white")
    for u in range(int(y0), int(y1), 12): d.line((x + x0, u, x + x0, u + 6), fill="white"); d.line((x + x1, u, x + x1, u + 6), fill="white")
    d.rectangle((x, th - 14, x + 60, th), fill="black"); d.text((x + 3, th - 13), f"{t:.2f}s", fill="yellow")
pl.save(f"{OUTDIR}/planche.jpg", quality=90)
print(f"fini -> {OUT} ({os.path.getsize(OUT) / 1e6:.1f} Mo, {lufs(OUT):.1f} LUFS), planche {OUTDIR}/planche.jpg")
