"""Miniature (couverture) : image de la vidéo + titre glissé derrière les cheveux + boîte bas.
Usage : python3 thumb.py video.mp4 TEMPS "TITRE" "SOUS-TITRE" "Texte boîte" "petit texte boîte" sortie_prefix [zoom]
Produit sortie_prefix_9x16.jpg (1080x1920) et sortie_prefix_4x5.jpg (1080x1350). Choisir TEMPS sur une image
où la personne regarde la caméra et où le haut de la tête laisse de la place au titre (sinon augmenter le zoom).
Couleurs : celles de kit/charte.json (ou du fichier donné par KIT_CHARTE)."""
import sys, os
KIT = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, KIT)
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from segment import person_mask
from vidlib import F_BLACK, F_XBOLD, F_SEMI, C, rgb

SRC, T, TITLE, SUB, LABEL, SMALL, PREFIX = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7]
Z = float(sys.argv[8]) if len(sys.argv) > 8 else 1.12
W, H = 1080, 1920
FOND, ACCENT, WHITE = rgb(C["fond"]), rgb(C["accent"]), (255, 255, 255)   # fond, accent, blanc
cap = cv2.VideoCapture(SRC); cap.set(cv2.CAP_PROP_POS_MSEC, T * 1000); ok, fr = cap.read(); assert ok
if fr.shape[1] != W or fr.shape[0] != H: fr = cv2.resize(fr, (W, H), interpolation=cv2.INTER_AREA)
m8 = (person_mask(fr, feather=1.5) * 255).astype(np.uint8)
m8 = cv2.GaussianBlur(cv2.erode(m8, np.ones((5, 5), np.uint8)), (0, 0), 2.0)
rgb = cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)
zw, zh = int(W * Z), int(H * Z); x0 = (zw - W) // 2
rgb = cv2.resize(rgb, (zw, zh), interpolation=cv2.INTER_LANCZOS4)[0:H, x0:x0 + W]
m8 = cv2.resize(m8, (zw, zh))[0:H, x0:x0 + W]
occ = np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(1.0))).astype(np.float32) / 255.0
band = occ[:, 340:740]                                   # bande centrale : évite le siège et les montants
rows = np.where((band > 0.5).sum(axis=1) > 40)[0]; head_top = int(rows.min()) if len(rows) else 600
print("haut de la tête à y =", head_top, "(si < 420 : choisir une autre image ou augmenter le zoom)")
head_top = max(head_top, 420)


def _occ(layer, occlude):
    if occlude is None: return layer
    a = np.asarray(layer.split()[3]).astype(np.float32) * (1 - occlude)
    layer = layer.copy(); layer.putalpha(Image.fromarray(a.astype(np.uint8))); return layer


def draw_text(img, text, font_path, size, cx, cy, fill, shadow=True, occlude=None):
    f = ImageFont.truetype(font_path, size); b = f.getbbox(text)
    x = cx - (b[2] - b[0]) / 2 - b[0]; y = cy - (b[3] - b[1]) / 2 - b[1]
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).text((x + 6, y + 12), text, font=f, fill=(0, 0, 0, 170))
        img.alpha_composite(_occ(sh.filter(ImageFilter.GaussianBlur(14)), occlude))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0)); ImageDraw.Draw(layer).text((x, y), text, font=f, fill=fill + (255,))
    img.alpha_composite(_occ(layer, occlude))


def fit(text, path, size, maxw):
    while size > 40:
        f = ImageFont.truetype(path, size); b = f.getbbox(text)
        if b[2] - b[0] <= maxw: return size
        size -= 8
    return size


def compose(crop_top, out_h, title_y, sub_y, title_size, sub_size, box_y, two_lines, out):
    arr = np.clip((np.asarray(Image.fromarray(rgb)).astype(np.float32) - 128) * 1.06 + 138, 0, 255)
    yy = np.arange(H)[:, None, None]; g_end = crop_top + (sub_y - crop_top) * 1.35
    grad = np.clip((g_end - yy) / (g_end - crop_top + 1), 0, 1) ** 1.3 * 0.74
    arr = arr * (1 - grad) + np.array(FOND, np.float32)[None, None, :] * grad
    canvas = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    draw_text(canvas, TITLE, F_BLACK, fit(TITLE, F_BLACK, title_size, 1000), W / 2, title_y, ACCENT, occlude=occ)
    draw_text(canvas, SUB, F_XBOLD, fit(SUB, F_XBOLD, sub_size, 1000), W / 2, sub_y, WHITE, occlude=occ)
    f = ImageFont.truetype(F_XBOLD, 86); b = f.getbbox(LABEL); lw = b[2] - b[0]
    if two_lines:
        f2 = ImageFont.truetype(F_SEMI, 40); b2 = f2.getbbox(SMALL); bw, bh = max(lw, b2[2] - b2[0]) + 150, 232
    else:
        bw, bh = lw + 150, 150
    bx = (W - bw) // 2
    box = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(box)
    d.rounded_rectangle((bx, box_y, bx + bw, box_y + bh), radius=26, fill=FOND + (235,))
    d.rounded_rectangle((bx + 26, box_y + 30, bx + 38, box_y + bh - 30), radius=6, fill=ACCENT + (255,))
    canvas.alpha_composite(box)
    if two_lines:
        draw_text(canvas, LABEL, F_XBOLD, 86, W / 2 + 22, box_y + 88, WHITE, shadow=False)
        draw_text(canvas, SMALL, F_SEMI, 40, W / 2 + 22, box_y + 174, ACCENT, shadow=False)
    else:
        draw_text(canvas, LABEL, F_XBOLD, 86, W / 2 + 22, box_y + bh / 2 - 2, WHITE, shadow=False)
    img = canvas.convert("RGB").crop((0, crop_top, W, crop_top + out_h))
    clean = Image.new("RGB", img.size); clean.paste(img); clean.save(out, quality=92, subsampling=0)
    print("écrit", out, img.size)


ht = head_top
compose(0, 1920, ht - 210, ht - 18, 285, 150, 1600, True, f"{PREFIX}_9x16.jpg")
compose(330, 1350, ht - 155, ht + 5, 250, 130, 1500, False, f"{PREFIX}_4x5.jpg")
