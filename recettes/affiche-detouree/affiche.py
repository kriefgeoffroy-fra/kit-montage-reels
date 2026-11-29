"""Affiche plein écran (annonce d'un match, d'un événement) : l'image se fige, le fond devient flou, couleur 1 à gauche et
couleur 2 à droite, les deux personnes restent nettes avec un liseré blanc, les noms en capitales Anton, la date et l'heure en
pastilles. Sortie : affiche.npy (images BGR 1080x1920) ou planche de contrôle. Les zones de détourage corrigées à la main
(plus bas, « retouches ») ne valent que pour l'image d'origine : à refaire pour chaque nouvelle image."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import sys, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W, H = 1080, 1920
N = 86
P = f"{TRAVAIL}/serie/polices"
ANTON, XB, XBI, BOLD = f"{P}/Anton-Regular.ttf", f"{P}/Poppins-ExtraBold.ttf", f"{P}/Poppins-ExtraBoldItalic.ttf", f"{P}/Poppins-Bold.ttf"
COULEUR_1, COULEUR_2, ENCRE, ETIQUETTE, BLANC = (78, 205, 196), (255, 107, 107), (26, 26, 46), (108, 92, 231), (255, 255, 255)   # serie/serie.json
# ------------------------------------------------------------------ les textes (à remplacer)
NIVEAU = "NIVEAU"
EQUIPE, CONTRE, ADVERSAIRE = "ÉQUIPE A", "CONTRE", "ÉQUIPE B"
DATE, HEURE, MENTION = "JOUR ET DATE", "HEURE", "À DOMICILE"
SRC, MATTE = f"{TRAVAIL}/affiche/image.png", f"{TRAVAIL}/affiche/matte.png"


def police(path, size): return ImageFont.truetype(path, size)


def taille_pour(texte, path, largeur, maxi=600):
    s = maxi
    while s > 20:
        b = police(path, s).getbbox(texte)
        if b[2] - b[0] <= largeur: return s
        s -= 2
    return s


def titre(texte, largeur, relief=13):
    """capitales Anton blanches, relief encre vers le bas et la droite"""
    s = taille_pour(texte, ANTON, largeur); f = police(ANTON, s); b = f.getbbox(texte); tw, th = b[2] - b[0], b[3] - b[1]; pad = 24
    im = Image.new("RGBA", (tw + 2 * pad + relief, th + 2 * pad + relief), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for k in range(relief, 0, -1): d.text((pad - b[0] + k, pad - b[1] + k), texte, font=f, fill=ENCRE + (255,))
    d.text((pad - b[0], pad - b[1]), texte, font=f, fill=BLANC + (255,), stroke_width=3, stroke_fill=ENCRE + (255,))
    d.text((pad - b[0], pad - b[1]), texte, font=f, fill=BLANC + (255,))
    return im


def etiquette(texte, path, size, fond, encre, padx, pady, rayon, espace=0, angle=0.0, ombre=True):
    f = police(path, size)
    if espace:
        ws = [f.getlength(c) for c in texte]; tw = int(sum(ws) + espace * (len(texte) - 1))
    else:
        tw = int(f.getlength(texte))
    asc, desc = f.getmetrics(); b = f.getbbox("H"); capH = b[3] - b[1]
    w, h = tw + 2 * padx, capH + 2 * pady
    im = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if ombre: d.rounded_rectangle((8 + 4, 8 + 5, 8 + w + 4, 8 + h + 5), rayon, fill=(0, 0, 0, 70))
    d.rounded_rectangle((8, 8, 8 + w, 8 + h), rayon, fill=fond + (255,))
    x = 8 + padx; y = 8 + pady - b[1]
    if espace:
        for c, cw in zip(texte, ws): d.text((x, y), c, font=f, fill=encre + (255,)); x += cw + espace
    else:
        d.text((x, y), texte, font=f, fill=encre + (255,))
    if angle: im = im.rotate(angle, expand=True, resample=Image.BICUBIC)
    return im


def fond_affiche(src):
    """image floutée, couleur 1 à gauche de la diagonale, couleur 2 à droite"""
    fl = cv2.GaussianBlur(src, (0, 0), 17)
    lum = cv2.cvtColor(fl, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    lum = np.clip(0.14 + 1.00 * lum ** 1.45, 0, 1.10)[..., None]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    xs = 770 - (770 - 330) * yy / H                       # la diagonale
    g = np.clip((xx - xs) / 3.0 + 0.5, 0, 1)[..., None]    # 0 à gauche (couleur 1), 1 à droite (couleur 2)
    c1 = np.float32(COULEUR_1[::-1]) * 0.90; c2 = np.float32(COULEUR_2[::-1]) * 0.92
    out = lum * (c1 * (1 - g) + c2 * g)
    trait = np.exp(-((xx - xs) / 2.2) ** 2)[..., None]     # filet clair sur la diagonale
    out = out * (1 - 0.35 * trait) + 255 * 0.35 * trait
    return np.clip(out, 0, 255).astype(np.float32)


def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def sortie(p):
    p = min(1.0, max(0.0, p)); return 1 - (1 - p) ** 3


def rebond(d, d0=0.11):
    if d <= 0: return 0.0
    if d < d0: return 1.14 * sortie(d / d0)
    if d < d0 + 0.09: return 1.14 - 0.14 * lisse((d - d0) / 0.09)
    return 1.0


def poser(dst, sprite, cx, cy, ech=1.0, alpha=1.0):
    """pose une image RGBA (numpy float) centrée en (cx, cy), à l'échelle ech"""
    if ech <= 0 or alpha <= 0: return
    h, w = sprite.shape[:2]
    M = np.float32([[ech, 0, cx - ech * w / 2], [0, ech, cy - ech * h / 2]])
    st = cv2.warpAffine(sprite, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    a = st[..., 3:4] / 255.0 * alpha
    dst[:] = dst * (1 - a) + st[..., 2::-1] * a


class Affiche:
    def __init__(self):
        self.src = cv2.imread(SRC).astype(np.float32)
        m = cv2.imread(MATTE, cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255.0
        lum = cv2.cvtColor(self.src.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        b1 = m[355:505, 262:345]; b1[lum[355:505, 262:345] > 75] = 0       # une personne du fond, collée à l'épaule de l'invité (lui est en sombre)
        m[918:966, 655:742] = 0                                            # un reflet du parquet collé à la hanche de l'autre personne
        nb, lab, st, _ = cv2.connectedComponentsWithStats((m > 0.5).astype(np.uint8), 8)
        garde = np.zeros(m.shape, np.uint8)
        for k in sorted(range(1, nb), key=lambda k: -st[k, cv2.CC_STAT_AREA])[:2]: garde |= (lab == k).astype(np.uint8)
        m = m * cv2.dilate(garde, np.ones((5, 5), np.uint8))
        self.m = m
        self.fond = fond_affiche(self.src.astype(np.uint8))
        lis = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))); lis = cv2.GaussianBlur(lis, (0, 0), 1.2)
        rgba = np.zeros((H, W, 4), np.float32)
        a = np.clip(m, 0, 1)[..., None]; l = np.clip(lis, 0, 1)[..., None]
        rgba[..., :3] = (self.src * a + 255.0 * (1 - a))[..., ::-1]         # personnes sur liseré blanc (RGB)
        rgba[..., 3] = l[..., 0] * 255.0
        self.gens = rgba
        np_ = lambda im: np.asarray(im).astype(np.float32)
        self.t_equipe = np_(titre(EQUIPE, 800)); self.t_adv = np_(titre(ADVERSAIRE, 890))
        self.e_niveau = np_(etiquette(NIVEAU, BOLD, 40, ENCRE, BLANC, 22, 15, 9, espace=3.5))
        self.e_contre = np_(etiquette(CONTRE, XBI, 58, ETIQUETTE, BLANC, 30, 20, 9, angle=8))
        self.p_date = np_(etiquette(DATE, XB, 84, COULEUR_2, ENCRE, 46, 36, 70, angle=1.6))
        self.p_heure = np_(etiquette(HEURE, XB, 126, COULEUR_1, ENCRE, 62, 44, 95, angle=-1.5))
        self.e_mention = np_(etiquette(MENTION, XBI, 46, ETIQUETTE, BLANC, 24, 17, 9, angle=-6))

    def image(self, k):
        t = k / 30.0
        e = sortie(t / 0.24)                                               # passage de l'image du plan à l'affiche
        out = self.src * (1 - e) + self.fond * e
        # les deux personnes glissent vers le bas et grossissent un peu, puis continuent d'avancer très lentement
        s = 1 + (0.12 + 0.03 * t / (N / 30)) * e; dy = 600 * e
        M = np.float32([[s, 0, W / 2 - s * W / 2], [0, s, dy]])
        g = cv2.warpAffine(self.gens, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        om = cv2.GaussianBlur(cv2.warpAffine(self.gens[..., 3], np.float32([[s, 0, W / 2 - s * W / 2 + 10], [0, s, dy + 14]]), (W, H)), (0, 0), 14)[..., None] / 255.0
        out = out * (1 - 0.38 * om * e)                                    # ombre douce derrière les silhouettes
        ga = g[..., 3:4] / 255.0 * (e if e < 1 else 1.0)
        base = out.copy()
        # titres derrière les têtes ? non : devant le fond, les personnes passent devant le bas des lettres
        def glisse(sp, x_g, y_h, t0, depuis):
            d = t - t0
            if d <= 0: return
            p = sortie(d / 0.22); h, w = sp.shape[:2]
            poser(base, sp, x_g + w / 2 + depuis * (1 - p), y_h + h / 2, 1.0, min(1.0, d / 0.10))
        glisse(self.t_equipe, 56, 276, 0.06, -140)
        glisse(self.t_adv, 100, 276 + self.t_equipe.shape[0] - 6, 0.16, 140)
        out = base * (1 - ga) + g[..., 2::-1] * ga
        d = t - 0.34
        if d > 0: poser(out, self.e_niveau, 52 + self.e_niveau.shape[1] / 2, 236, 1.0, min(1.0, d / 0.14))
        hc = 276 + self.t_equipe.shape[0] - 6
        poser(out, self.e_contre, 250, hc + 10, rebond(t - 0.44))
        poser(out, self.p_date, 540, 1296, rebond(t - 0.58))
        poser(out, self.p_heure, 432, 1452, rebond(t - 0.74))
        poser(out, self.e_mention, 838, 1452, rebond(t - 0.92))
        fl = 0.55 * max(0.0, 1 - t / 0.12) ** 1.5                           # petit éclair à l'arrivée
        if fl > 0: out = out * (1 - fl) + 255.0 * fl
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    A = Affiche()
    if len(sys.argv) > 1 and sys.argv[1] == "planche":
        cells = []
        for k in [0, 2, 4, 6, 9, 12, 16, 20, 24, 30, 40, 85]:
            c = cv2.resize(A.image(k), (300, 533), interpolation=cv2.INTER_AREA); cv2.putText(c, f"{k} {k / 30:.2f}s", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
        cv2.imwrite(f"{TRAVAIL}/look/aff_a.jpg", np.vstack([np.hstack(cells[:6]), np.hstack(cells[6:])]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        cv2.imwrite(f"{TRAVAIL}/look/aff_fin.jpg", A.image(85), [cv2.IMWRITE_JPEG_QUALITY, 92])
    else:
        np.save(f"{TRAVAIL}/affiche/affiche.npy", np.stack([A.image(k) for k in range(N)])); print("affiche.npy écrit")
