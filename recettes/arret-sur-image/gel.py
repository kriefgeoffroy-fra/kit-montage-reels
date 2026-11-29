"""Arrêt sur image de l'ouverture : le ballon est dans le filet, l'image se fige, éclair blanc, l'émoji arrive en rebond, puis le
cadre glisse vers le bas pour laisser la place au titre. Tout part d'une seule image (4K + zone corrigée), donc aucun pixel ne bouge
à part le cadre et l'émoji. Sortie : gel.npy (images BGR 1080x1920) ou planche de contrôle."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import sys, pickle, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, f"{TRAVAIL}/vfx")
from base import fr, from_ref
W, H = 1080, 1920
IG = 106                                   # image figée (ballon dans le filet)
N = 100                                    # durée de l'arrêt sur image, en images
RC = (868.5, 551.5)
HX, HY = from_ref(IG, RC)                  # centre du cercle dans l'image 1080p
RES = pickle.load(open(f"{TRAVAIL}/vfx/resultat.pkl", "rb"))
F4 = np.memmap(f"{TRAVAIL}/vfx/piece/hook4k.bgr", dtype=np.uint8, mode="r", shape=(60, 2 * H, 2 * W, 3))


def toile():
    """image 4K entière, avec la zone corrigée (ballon, filet) reprise du plan retouché en 1080p"""
    B = np.asarray(F4[IG - 66]).astype(np.float32)
    R = RES[IG].astype(np.float32); F = fr(IG).astype(np.float32)
    m = (np.abs(R - F).max(2) > 3.0).astype(np.uint8)
    m = cv2.dilate(m, np.ones((7, 7), np.uint8)); m = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.0)
    ys, xs = np.where(m > 0.002); y0, y1, x0, x1 = max(0, ys.min() - 8), min(H, ys.max() + 9), max(0, xs.min() - 8), min(W, xs.max() + 9)
    A = np.float32([[2, 0, 0.5 - 2 * x0], [0, 2, 0.5 - 2 * y0]]); size = (2 * (x1 - x0), 2 * (y1 - y0))
    Ru = cv2.warpAffine(R[y0:y1, x0:x1], np.float32([[2, 0, 0.5], [0, 2, 0.5]]), size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    Mu = np.clip(cv2.warpAffine(m[y0:y1, x0:x1], np.float32([[2, 0, 0.5], [0, 2, 0.5]]), size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), 0, 1)[..., None]
    B[2 * y0:2 * y1, 2 * x0:2 * x1] = Mu * Ru + (1 - Mu) * B[2 * y0:2 * y1, 2 * x0:2 * x1]
    return np.clip(B, 0, 255).astype(np.uint8)


def autocollant(car, taille=300, bord=11):
    """émoji en autocollant : liseré blanc, ombre douce. Renvoie une image RGBA et son centre."""
    f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)
    im = Image.new("RGBA", (170, 170), (0, 0, 0, 0)); ImageDraw.Draw(im).text((12, 12), car, font=f, embedded_color=True)
    im = im.crop(im.getbbox()); e = taille / max(im.size)
    im = im.resize((int(im.width * e), int(im.height * e)), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=2.0, percent=60, threshold=0))
    pad = bord + 40; c = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    a = Image.new("L", c.size, 0); a.paste(im.split()[3], (pad, pad))
    lis = a.filter(ImageFilter.MaxFilter(2 * bord + 1)).filter(ImageFilter.GaussianBlur(1.2))
    lis = lis.point(lambda v: min(255, int(v * 1.6)))
    omb = Image.new("L", c.size, 0); omb.paste(lis, (0, 10)); omb = omb.filter(ImageFilter.GaussianBlur(12)).point(lambda v: int(v * 0.45))
    c.paste((26, 26, 46, 255), (0, 0), omb)                               # ombre couleur encre
    blanc = Image.new("RGBA", c.size, (255, 255, 255, 255)); c.paste(blanc, (0, 0), lis)
    c.alpha_composite(im, (pad, pad))
    return np.asarray(c).astype(np.float32)


def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def sortie(p):
    p = min(1.0, max(0.0, p)); return 1 - (1 - p) ** 3


# ---------------------------------------------------------------- le cadre : (zoom, position du cercle à l'écran) à l'instant t
Z0 = 2.5                                   # zoom du plan au moment où il se fige (zoom.py)
X0, Y0, W0 = 648.0, 230.5, 432.0           # fenêtre du plan à cet instant, en pixels 1080p
SX0, SY0 = (HX - X0) / W0, (HY - Y0) / (W0 * 16 / 9)       # position du cercle à l'écran quand l'image se fige
T_GLISSE, D_GLISSE = 0.62, 0.50            # le cadre glisse : le panier descend sous le titre
SY1, SX1 = 0.705, 0.50
T_EMOJI = 0.07


def cadre(t):
    z = Z0 * (1 + 0.075 * sortie(t / 0.22) + 0.035 * t / (N / 30))
    g = lisse((t - T_GLISSE) / D_GLISSE)
    sx, sy = SX0 + (SX1 - SX0) * g, SY0 + (SY1 - SY0) * g
    w = W / z; h = w * 16 / 9
    return HX - sx * w, HY - sy * h, w, sx, sy


def rebond(d):
    """échelle de l'émoji d secondes après son arrivée"""
    if d <= 0: return 0.0
    if d < 0.11: return 1.22 * sortie(d / 0.11)
    if d < 0.20: return 1.22 - 0.28 * lisse((d - 0.11) / 0.09)
    if d < 0.29: return 0.94 + 0.06 * lisse((d - 0.20) / 0.09)
    return 1.0


def image(k, T4, S, pos=(-338, 22), angle=-11):
    t = k / 30.0
    x0, y0, w, sx, sy = cadre(t)
    s = W / (2 * w)                                                       # pixels 4K -> écran
    A = np.float32([[s, 0, (0.5 - 2 * x0) * s - 0.5], [0, s, (0.5 - 2 * y0) * s - 0.5]])
    out = cv2.warpAffine(T4, A, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    e = rebond(t - T_EMOJI)
    if e > 0:
        rot = angle - 14 * (1 - sortie((t - T_EMOJI) / 0.25))
        cx, cy = sx * W + pos[0], sy * H + pos[1]                         # l'émoji reste accroché au panier pendant la glissade
        hh, ww = S.shape[:2]
        M = cv2.getRotationMatrix2D((ww / 2, hh / 2), rot, e); M[0, 2] += cx - ww / 2; M[1, 2] += cy - hh / 2
        st = cv2.warpAffine(S, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        al = np.clip(st[..., 3:4] / 255.0, 0, 1)
        out = out * (1 - al) + st[..., 2::-1] * al                        # RGBA -> BGR
    fl = 0.86 * max(0.0, 1 - t / 0.17) ** 1.6                             # éclair blanc au moment où l'image se fige
    if fl > 0: out = out * (1 - fl) + 255.0 * fl
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    T4 = toile(); S = autocollant("\U0001F60E")
    print("cercle", round(HX, 1), round(HY, 1), "| écran au gel", round(SX0, 3), round(SY0, 3), "| autocollant", S.shape)
    if len(sys.argv) > 1 and sys.argv[1] == "planche":
        ks = [0, 2, 4, 6, 8, 12, 20, 24, 28, 32, 36, 99]
        cells = []
        for k in ks:
            c = cv2.resize(image(k, T4, S), (300, 533), interpolation=cv2.INTER_AREA)
            cv2.putText(c, f"{k} {k / 30:.2f}s", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
        cv2.imwrite(f"{TRAVAIL}/look/gel_a.jpg", np.hstack(cells[:6]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        cv2.imwrite(f"{TRAVAIL}/look/gel_b.jpg", np.hstack(cells[6:]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        cv2.imwrite(f"{TRAVAIL}/look/gel_12.jpg", image(14, T4, S), [cv2.IMWRITE_JPEG_QUALITY, 92])
        cv2.imwrite(f"{TRAVAIL}/look/gel_99.jpg", image(99, T4, S), [cv2.IMWRITE_JPEG_QUALITY, 92])
    else:
        np.save(f"{TRAVAIL}/gel/gel.npy", np.stack([image(k, T4, S) for k in range(N)]))
        print("gel.npy écrit")
