"""Miniature d'un épisode de série : étiquette de la série en haut à droite (capitales italiques blanches), petite étiquette
blanche de chiffres, titre en capitales Anton blanches,
ligne d'infos en capitales, lieu en petites capitales grises, fondu sombre en bas. Sorties 9:16 et 4:5.
Usage : python3 miniature.py textes.json IMAGE sortie_prefix [zoom] [cx] [cy]
IMAGE : un fichier image, ou ID@secondes pour prendre l'image dans un rush du téléphone (120000@56.72 : voir rushs.py), convertie en SDR.
textes.json : {"serie": "...", "chiffres": ["...", "..."], "titre": ["...", "..."], "infos": ["...", "..."], "lieu": "..."}"""
import sys, os, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from charte import P_XBI, P_XB, P_B, P_SB, ANTON, ETIQUETTE, ENCRE, rgb, police

TX = json.load(open(sys.argv[1], encoding="utf-8")); SRC, PREFIX = sys.argv[2], sys.argv[3]
Z = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
CX = float(sys.argv[5]) if len(sys.argv) > 5 else 0.5
CY = float(sys.argv[6]) if len(sys.argv) > 6 else 0.5
W, H = 1080, 1920
BLANC, GRIS, NOIR = (255, 255, 255), (206, 210, 216), (8, 10, 14)

if "@" in SRC and not os.path.exists(SRC):
    import subprocess, tempfile
    from rushs import src as rush
    n, t = SRC.split("@"); png = os.path.join(tempfile.mkdtemp(), "image.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", rush(n), "-frames:v", "1", "-vf",
                    "zscale=t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=full,"
                    "format=rgb24", png], check=True)
    SRC = png
im = Image.open(SRC).convert("RGB"); sw, sh = im.size
cw, ch = int(sw / Z), int(sh / Z); x0, y0 = int((sw - cw) * CX), int((sh - ch) * CY)
im = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
im = ImageEnhance.Contrast(im).enhance(1.06); im = ImageEnhance.Color(im).enhance(1.08)
arr = np.asarray(im).astype(np.float32)
yy = np.arange(H, dtype=np.float32)[:, None, None]
g = np.clip((yy - 740) / (1290 - 740), 0, 1) ** 0.95 * 0.93          # fondu sombre vers le bas
gt = np.clip((470 - yy) / 470, 0, 1) ** 1.6 * 0.22                    # léger voile en haut, sous l'étiquette
arr = arr * (1 - g) + np.array(NOIR, np.float32) * g
arr = arr * (1 - gt) + np.array(NOIR, np.float32) * gt
cv = Image.fromarray(arr.clip(0, 255).astype(np.uint8)).convert("RGBA")
d = ImageDraw.Draw(cv)


def etiquette(x, y, texte, path, size, fond, encre, padx=24, pady=14, droite=False):
    f = police(path, size); l, t, r, b = f.getbbox(texte, anchor="ls"); cap = f.getbbox("H", anchor="ls"); hcap = -cap[1]
    w, h = (r - l) + 2 * padx, hcap + 2 * pady
    if droite: x = x - w
    d.rounded_rectangle((x, y, x + w, y + h), radius=5, fill=fond + (255,))
    d.text((x + padx - l, y + pady + hcap), texte, font=f, fill=encre + (255,), anchor="ls")
    return w, h


def segments(x, y, morceaux, path, size, encre, fond=None, padx=22, pady=14, ecart=18, rayon=5, largeur_max=None):
    """morceaux de texte séparés par une pastille ronde dessinée ; y = haut de la boîte (ou des capitales s'il n'y a pas de fond)"""
    while True:
        f = police(path, size); hcap = -f.getbbox("H", anchor="ls")[1]
        ws = [f.getlength(m) for m in morceaux]; dot = max(6, round(size * 0.20))
        total = sum(ws) + (len(morceaux) - 1) * (2 * ecart + dot)
        if not largeur_max or total <= largeur_max or size <= 20: break
        size -= 1
    if fond:
        d.rounded_rectangle((x, y, x + total + 2 * padx, y + hcap + 2 * pady), radius=rayon, fill=fond + (255,)); cx, by = x + padx, y + pady + hcap
    else:
        cx, by = x, y + hcap
    for i, m in enumerate(morceaux):
        d.text((cx, by), m, font=f, fill=encre + (255,), anchor="ls"); cx += ws[i]
        if i < len(morceaux) - 1:
            c = cx + ecart + dot / 2; cy = by - hcap / 2
            d.ellipse((c - dot / 2, cy - dot / 2, c + dot / 2, cy + dot / 2), fill=encre + (255,)); cx += 2 * ecart + dot
    return hcap + (2 * pady if fond else 0)


def titre_ombre(x, y, texte, f):
    global cv, d
    o = Image.new("RGBA", cv.size, (0, 0, 0, 0)); ImageDraw.Draw(o).text((x, y + 6), texte, font=f, fill=(0, 0, 0, 150), anchor="ls")
    cv.alpha_composite(o.filter(ImageFilter.GaussianBlur(10))); d = ImageDraw.Draw(cv)
    d.text((x, y), texte, font=f, fill=BLANC + (255,), anchor="ls")


X = 60
etiquette(W - X, 345, TX["serie"], P_XBI, 36, rgb(ETIQUETTE), BLANC, padx=24, pady=17, droite=True)
size = 196; f = police(ANTON, size)
while max(f.getlength(t) for t in TX["titre"]) > W - 2 * X - 20 and size > 100:
    size -= 4; f = police(ANTON, size)
hcap = -f.getbbox("H", anchor="ls")[1]
accent = any(c in "ÀÂÄÉÈÊËÎÏÔÖÙÛÜ" for t in TX["titre"][1:] for c in t)      # une capitale accentuée demande plus d'interligne
pas = int(hcap * (1.32 if accent else 1.15))
y_lieu = 1566                                                         # haut des capitales du lieu
y_info = y_lieu - 62
base2 = y_info - 44; base1 = base2 - pas                              # lignes de base du titre
y_chiffres = base1 - hcap - 34 - 58
segments(X, y_chiffres, TX["chiffres"], P_XB, 30, rgb(ENCRE), fond=BLANC, largeur_max=W - 2 * X - 44)
for t, b in zip(TX["titre"], (base1, base2)): titre_ombre(X - f.getbbox(t, anchor="ls")[0], b, t, f)
segments(X, y_info, TX["infos"], P_B, 31, BLANC, largeur_max=W - 2 * X)
fl = police(P_SB, 27); x = X
for chx in TX["lieu"]:                                                # lieu en capitales espacées
    d.text((x, y_lieu + -fl.getbbox("H", anchor="ls")[1]), chx, font=fl, fill=GRIS + (255,), anchor="ls"); x += fl.getlength(chx) + 3.2
out = Image.new("RGB", cv.size); out.paste(cv.convert("RGB"))
out.save(f"{PREFIX}_9x16.jpg", quality=93, subsampling=0)
c45 = out.crop((0, 285, W, 285 + 1350)); c2 = Image.new("RGB", c45.size); c2.paste(c45); c2.save(f"{PREFIX}_4x5.jpg", quality=93, subsampling=0)
print("écrit", f"{PREFIX}_9x16.jpg", f"{PREFIX}_4x5.jpg", "| titre", size, "px, bloc de", y_chiffres, "à", y_lieu + 30)
