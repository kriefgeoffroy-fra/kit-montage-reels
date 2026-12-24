"""Charte d'une série de vidéos : couleurs, polices et éléments d'habillage communs à tous les épisodes.
Pastilles aux deux couleurs de la série, texte qui passe derrière les têtes, carton de nom (nom en capitales condensées,
fonction sur l'étiquette de la série), chapitres, listes, titre d'ouverture. Couleurs et textes fixes : serie.json
(ou le fichier donné par la variable SERIE_CHARTE)."""
import os, sys, subprocess, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kit"))
from vidlib import col, alpha, rrect, W, H, FPS

FONTS = f"{HERE}/polices"                    # dossier passé à libass (fontsdir) : Poppins + Anton, sous licence OFL
P_XB = f"{FONTS}/Poppins-ExtraBold.ttf"
P_XBI = f"{FONTS}/Poppins-ExtraBoldItalic.ttf"
P_B = f"{FONTS}/Poppins-Bold.ttf"
P_BI = f"{FONTS}/Poppins-BoldItalic.ttf"
P_SB = f"{FONTS}/Poppins-SemiBold.ttf"
P_M = f"{FONTS}/Poppins-Medium.ttf"
ANTON = f"{FONTS}/Anton-Regular.ttf"

try:
    REGLAGES = json.load(open(os.environ.get("SERIE_CHARTE") or f"{HERE}/serie.json", encoding="utf-8"))
except (OSError, ValueError):
    REGLAGES = {}
_C = {"couleur_1": "4ECDC4", "couleur_2": "FF6B6B", "encre": "1A1A2E", "etiquette": "6C5CE7", "blanc": "FFFFFF", "creme": "F5F5F0"}
_C.update({k: str(v).lstrip("#").upper() for k, v in REGLAGES.get("couleurs", {}).items() if k in _C})
COULEUR_1 = _C["couleur_1"]    # pastilles (en alternance avec la couleur 2), vague du haut de la signature
COULEUR_2 = _C["couleur_2"]    # pastilles, texte derrière les têtes, mot courant des sous-titres, barre de progression
ENCRE = _C["encre"]            # texte sombre des pastilles et de la signature
ETIQUETTE = _C["etiquette"]    # étiquette de la série (titre, miniatures, cartons de nom)
BLANC = _C["blanc"]
CREME = _C["creme"]
NOM_SERIE = REGLAGES.get("nom_serie", "NOM DE LA SÉRIE")

# Zone utile d'un reel sur Instagram : en 1080 x 1920, rien d'important sous y = 1440 ni dans les 230 px de droite
# (légende, boutons et bandeau du son les recouvrent), ni au-dessus de y = 230. Le carton de nom tient de 1240 à 1415 ;
# pendant qu'il est là, les sous-titres montent à 1120 au lieu de 1400. La signature de fin (fin.py,
# ../hyperframes/projet/fin.html) garde ses pastilles au-dessus de 1440.
Y_UTILE_BAS, X_UTILE_DROITE = 1440, 1080 - 230
Y_CARTON = 1240
Y_SOUS_TITRES_CARTON = 1120


def rgb(hexa):
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


_fc, _mc = {}, {}


def police(path, size):
    k = (path, size)
    if k not in _fc: _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


def larg(texte, path, size):
    b = police(path, size).getbbox(texte)
    return b[2] - b[0]


def fs(path, px):
    """Taille ASS (\\fs) qui donne un corps réel de `px` pixels : libass cale la hauteur sur usWinAscent + usWinDescent."""
    if path not in _mc:
        from fontTools.ttLib import TTFont
        f = TTFont(path); _mc[path] = (f["OS/2"].usWinAscent + f["OS/2"].usWinDescent) / f["head"].unitsPerEm
    return round(px * _mc[path], 1)


STYLES = {   # styles ASS de la série : (police, taille, couleur, contour, ombre)
    "PopX": ("Poppins ExtraBold", 100, BLANC, 0, 0),
    "PopB": ("Poppins", 100, BLANC, 0, 0),
    "PopSB": ("Poppins SemiBold", 100, BLANC, 0, 0),
    "PopM": ("Poppins Medium", 100, BLANC, 0, 0),
    "Anton": ("Anton", 100, BLANC, 0, 0),
    "Cap": ("Poppins ExtraBold", 100, BLANC, 6, 0),
}


def pour_ass(hexa):
    """Couleur à donner au filtre ass pour retrouver `hexa` à l'image. Le filtre ass de ffmpeg 6.1 convertit ses couleurs avec la
    matrice BT.601 alors que la vidéo est en BT.709 : sans cette correction, un vert vif perd une quinzaine de niveaux sur son canal
    vert et les teintes saturées se décalent (mesuré le 8 décembre 2026 sur un rendu). Les gris, le blanc et le noir ne bougent pas."""
    r, g, b = rgb(hexa)
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b; cb = (b - y) / 1.8556; cr = (r - y) / 1.5748          # ce que l'image doit contenir (BT.709)
    v = (y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb)                          # la couleur qui y mène par BT.601
    return "%02X%02X%02X" % tuple(max(0, min(255, int(round(c)))) for c in v)


def compenser_ass(a):
    """Corrige toutes les couleurs d'un habillage ASS (objet Ass du kit), juste avant son écriture : pastilles, cartons, chapitres et
    mot courant des sous-titres retrouvent à l'image les couleurs de la charte, les mêmes que les vagues et le texte derrière les têtes.
    Les gris, le blanc et le noir ne bougent pas. À n'appeler qu'une fois par habillage."""
    import re

    def rep(m):
        bgr = m.group(3); h = pour_ass(bgr[4:6] + bgr[2:4] + bgr[0:2])
        return f"{m.group(1)}&H{m.group(2) or ''}{h[4:6]}{h[2:4]}{h[0:2]}&"
    a.ev = [ev[:4] + (re.sub(r"(\\[1234]?c)&H([0-9A-Fa-f]{2})?([0-9A-Fa-f]{6})&", rep, ev[4]),) for ev in a.ev]
    a.styles = {k: (v[0], v[1], pour_ass(v[2])) + tuple(v[3:]) for k, v in a.styles.items()}
    return a


def installer(a):
    """ajoute les styles de la série à un objet Ass du kit"""
    a.styles.update(STYLES)
    return a


def cercle(d):
    r = d / 2; k = 0.5523 * r
    return (f"m {r} 0 b {r + k} 0 {d} {r - k} {d} {r} b {d} {r + k} {r + k} {d} {r} {d} "
            f"b {r - k} {d} 0 {r + k} 0 {r} b 0 {r - k} {r - k} 0 {r} 0")


# ------------------------------------------------------------------ pastilles (mots qui popent)
def pastille(a, t, dur, texte, cx, cy, couleur=COULEUR_2, size=96, rot=-3, layer=6, fo=0.16):
    """Mot en capitales Poppins ExtraBold encre sur pastille aux couleurs de la série.
    Plusieurs lignes (séparées par \\n) = pastilles empilées, légèrement désaxées."""
    lignes = texte.split("\n")
    while max(larg(l, P_XB, size) for l in lignes) + 0.6 * size > 980 and size > 56: size -= 4
    h = int(size * 1.46); pas = int(h * 0.94)
    y0 = cy - pas * (len(lignes) - 1) / 2
    pop = "\\fscx40\\fscy40\\t(0,110,\\fscx110\\fscy110)\\t(110,200,\\fscx100\\fscy100)"
    for i, l in enumerate(lignes):
        w = larg(l, P_XB, size) + int(0.60 * size); y = int(y0 + i * pas)
        r = rot if i % 2 == 0 else -rot * 0.6
        t0 = t + 0.07 * i
        base = f"\\an5\\pos({cx},{y})\\org({cx},{y})\\frz{r}\\fad(0,{int(fo * 1000)}){pop}"
        a.ev.append((layer, t0, t + dur, "Draw", f"{{{base}\\1c{col(couleur)}\\bord0\\shad3\\4c&H000000&\\4a&HB0&\\p1}}{rrect(w, h, h // 2)}{{\\p0}}"))
        a.ev.append((layer + 1, t0, t + dur, "PopX", f"{{{base}\\fs{fs(P_XB, size)}\\1c{col(ENCRE)}\\bord0\\shad0}}{l}"))


# ------------------------------------------------------------------ étiquettes (série, cartons de nom)
def etiquette(a, t0, t1, x, y, texte, size=40, fond=ETIQUETTE, encre=BLANC, police_=P_XBI, style="PopX", italique=True,
              an=7, padx=26, pady=13, slide=0, fi=0.22, fo=0.2, layer=4, rayon=6):
    """Rectangle plein + texte ; (x, y) = coin haut gauche (an=7) ou centre haut (an=8). Renvoie (largeur, hauteur)."""
    w = larg(texte, police_, size) + 2 * padx; h = int(size * 1.05) + 2 * pady
    bx = x if an == 7 else x - w // 2
    mvb = f"\\move({bx + slide},{y},{bx},{y},0,{int(fi * 1000)})" if slide else f"\\pos({bx},{y})"
    tx, ty = bx + w // 2, y + h // 2
    mvt = f"\\move({tx + slide},{ty},{tx},{ty},0,{int(fi * 1000)})" if slide else f"\\pos({tx},{ty})"
    fad = f"\\fad({int(fi * 1000)},{int(fo * 1000)})"
    a.ev.append((layer, t0, t1, "Draw", f"{{\\an7{mvb}\\1c{col(fond)}\\bord0\\shad0{fad}\\p1}}{rrect(w, h, rayon)}{{\\p0}}"))
    it = ("\\i1" if italique else "") + ("\\b1" if style == "PopB" else "")      # PopB = famille Poppins : gras explicite, sinon libass prend le Regular
    a.ev.append((layer + 1, t0, t1, style, f"{{\\an5{mvt}\\fs{fs(police_, size)}{it}\\1c{col(encre)}\\bord0\\shad0{fad}}}{texte}"))
    return w, h


def carton_nom(a, t0, t1, nom, fonction, x=64, y=Y_CARTON, size=92):
    """Carton de nom : nom en capitales Anton blanches sur étiquette encre, fonction en italique sur l'étiquette de la série.
    (x, y) : coin haut gauche ; 175 px de haut avec les tailles par défaut. Un nom ou une fonction trop longs rapetissent
    pour ne pas entrer dans les 230 px de droite (X_UTILE_DROITE)."""
    nom = nom.upper()
    while larg(nom, ANTON, size) + 52 > X_UTILE_DROITE - x and size > 60: size -= 2
    sf = 38
    while larg(fonction, P_BI, sf) + 44 > X_UTILE_DROITE - x and sf > 28: sf -= 1
    w1, h1 = etiquette(a, t0, t1, x, y, nom, size=size, fond=ENCRE, encre=BLANC, police_=ANTON, style="Anton", italique=False,
                       padx=26, pady=10, slide=-40, rayon=4)
    etiquette(a, t0 + 0.12, t1, x, y + h1 - 2, fonction, size=sf, fond=ETIQUETTE, encre=BLANC, police_=P_BI, style="PopB", padx=22, pady=11,
              slide=-40, rayon=4)


def chapitre(a, t0, t1, texte, x=56, y=196, size=30):
    """Pastille de chapitre en haut à gauche : fond encre, point de couleur, Poppins SemiBold blanc."""
    w = larg(texte, P_SB, size) + 76; h = 56
    a.ev.append((2, t0, t1, "Draw", f"{{\\an7\\pos({x},{y})\\1c{col(ENCRE)}\\1a{alpha(0.82)}\\bord0\\shad0\\fad(300,300)\\p1}}{rrect(w, h, h // 2)}{{\\p0}}"))
    a.ev.append((3, t0, t1, "Draw", f"{{\\an7\\pos({x + 22},{y + 19})\\1c{col(COULEUR_2)}\\bord0\\shad0\\fad(300,300)\\p1}}{cercle(18)}{{\\p0}}"))
    a.ev.append((3, t0, t1, "PopSB", f"{{\\an4\\pos({x + 52},{y + h // 2})\\fs{fs(P_SB, size)}\\1c{col(BLANC)}\\bord0\\shad0\\fad(300,300)}}{texte}"))


def liste(a, items, t_end, x=64, y0=640, size=38, gap=70):
    """Liste qui s'empile au rythme de la voix : lignes blanches sur fond encre, barre de couleur à gauche."""
    for i, (texte, t) in enumerate(items):
        y = y0 + i * gap; w = larg(texte, P_SB, size) + 62; h = int(size * 1.5)
        fad = "\\fad(180,200)"
        a.ev.append((2, t, t_end, "Draw", f"{{\\an7\\move({x - 30},{y - h // 2},{x},{y - h // 2},0,180)\\1c{col(ENCRE)}\\1a{alpha(0.86)}\\bord0\\shad0{fad}\\p1}}{rrect(w, h, 8)}{{\\p0}}"))
        a.ev.append((3, t, t_end, "Draw", f"{{\\an7\\move({x - 30},{y - h // 2 + 9},{x},{y - h // 2 + 9},0,180)\\1c{col(COULEUR_2)}\\bord0\\shad0{fad}\\p1}}m 0 0 l 8 0 l 8 {h - 18} l 0 {h - 18}{{\\p0}}"))
        a.ev.append((3, t, t_end, "PopSB", f"{{\\an4\\move({x + 2},{y},{x + 32},{y},0,180)\\fs{fs(P_SB, size)}\\1c{col(BLANC)}\\bord0\\shad0{fad}}}{texte}"))


def titre(a, t0, t1, serie, lignes, y=300):
    """Titre d'ouverture, comme la miniature : étiquette de la série, titre en capitales Anton blanches."""
    a.ev.append((3, t0, t1, "Draw", f"{{\\an7\\pos(40,{y - 70})\\1c{col(ENCRE)}\\1a{alpha(0.50)}\\bord0\\shad0\\blur40\\fad(250,250)\\p1}}{rrect(1000, 640, 60)}{{\\p0}}"))
    etiquette(a, t0, t1, 540, y, serie, size=44, an=8, padx=30, pady=15, fi=0.2, fo=0.25, layer=4)
    yy = y + 150
    for i, (texte, size) in enumerate(lignes):
        pop = "\\fscx70\\fscy70\\t(0,140,\\fscx104\\fscy104)\\t(140,230,\\fscx100\\fscy100)"
        a.ev.append((5, t0 + 0.16 + 0.22 * i, t1, "Anton", f"{{\\an8\\pos(540,{yy})\\fs{fs(ANTON, size)}\\1c{col(BLANC)}\\3c{col(ENCRE)}\\bord3\\shad6\\4c{col(ENCRE)}\\4a&H60&"
                                                           f"\\fad(60,250){pop}}}{texte}"))
        yy += int(size * 1.12)


# ------------------------------------------------------------------ texte qui passe derrière les têtes
def _calque_texte(texte, size, couleur, op, path):
    f = police(path, size); b = f.getbbox(texte); tw, th = b[2] - b[0], b[3] - b[1]; pad = 40
    img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad - b[0] + 4, pad - b[1] + 7), texte, font=f, fill=(0, 0, 0, 105))
    img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(9)))
    ImageDraw.Draw(img).text((pad - b[0], pad - b[1]), texte, font=f, fill=tuple(couleur) + (int(255 * op),))
    return img


def derriere(video, t0, t1, texte, sortie, size=200, y=430, couleur=None, op=0.92, path=P_XB, mask_fn=None, fps=FPS):
    """Texte en grand qui défile de droite à gauche derrière les personnes (détourage une image sur deux)."""
    import cv2
    couleur = couleur or rgb(COULEUR_2)
    calque = np.array(_calque_texte(texte, size, couleur, op, path)).astype(np.float32) / 255.0
    lh, lw = calque.shape[:2]
    n = int(round(t1 * fps)) - int(round(t0 * fps))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-i", video, "-frames:v", str(n),
                            "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=bgr24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    frames = []
    for _ in range(n):
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3: break
        frames.append(np.frombuffer(buf, np.uint8).reshape(H, W, 3))
    dec.stdout.close(); dec.wait(); n = len(frames)
    masks = [None] * n
    for i in range(0, n, 2): masks[i] = mask_fn(frames[i])
    for i in range(1, n, 2):
        m0 = masks[i - 1]; m1 = masks[i + 1] if i + 1 < n else masks[i - 1]; masks[i] = (m0 + m1) * 0.5
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-an",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "12", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    xa, xb = W + 10, -lw - 10
    for i in range(n):
        p = i / max(1, n - 1); q = p + 0.5 * (p * p * (3 - 2 * p) - p)
        x = int(round(xa + (xb - xa) * q)); yy = int(round(y - lh / 2))
        fr = frames[i].astype(np.float32)
        x0, x1, y0, y1 = max(0, x), min(W, x + lw), max(0, yy), min(H, yy + lh)
        if x1 > x0 and y1 > y0:
            sub = calque[y0 - yy:y1 - yy, x0 - x:x1 - x]
            al = sub[..., 3:4] * (1.0 - masks[i][y0:y1, x0:x1, None])
            fr[y0:y1, x0:x1] = fr[y0:y1, x0:x1] * (1 - al) + sub[..., :3][..., ::-1] * 255.0 * al
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    return n / fps
