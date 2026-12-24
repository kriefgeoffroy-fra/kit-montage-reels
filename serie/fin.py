"""Signature de fin d'un épisode de série : deux vagues aux couleurs de la série montent sur le dernier plan, qui continue de
jouer puis se floute ; panneau blanc, nom, activité, puis trois pastilles (site, compte, abonnement). Textes et couleurs : serie.json.
Usage : python3 fin.py montage.mov t0 duree sortie.mp4      (t0 = instant du montage où la signature démarre)"""
import sys, os, subprocess
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from charte import W, H, FPS, P_XB, P_B, P_M, COULEUR_1, COULEUR_2, ENCRE, REGLAGES, rgb, police

_SIG = REGLAGES.get("signature", {})
NOM = _SIG.get("nom", "Prénom Nom")
FONCTION = _SIG.get("fonction", "Ce que vous faites, et où")
PASTILLES = [tuple(p) for p in _SIG.get("pastilles", [["votre-site.fr", "site"], ["@votre.compte", "couleur_1"], ["Abonnez-vous", "couleur_2"]])]


def _onde(base, amp, phase, periode=1.6):
    """bord d'une vague : sinusoïde douce sur la largeur de l'image (pixels d'une image 1080 x 1920)"""
    x = np.arange(W, dtype=np.float32) / W
    return (base + amp * np.sin(2 * np.pi * x / periode + phase)).astype(np.float32)[None, :]


# Zone utile d'un reel sur Instagram : rien d'important sous y = 1440. Toute la signature est remontée de 120 px pour que
# la dernière pastille (l'appel à s'abonner) reste au-dessus : sans cela, elle irait de 1391 à 1485.
REMONTEE = 120
_HAUT_1 = _onde(395 - REMONTEE, 45, 0.6)      # haut de la vague 1
_JONCTION = _onde(600 - REMONTEE, 45, 0.9)    # jonction des deux vagues
_BAS_2 = _onde(800 - REMONTEE, 35, 1.2)       # bas de la vague 2, haut du panneau blanc
Y_NOM, Y_FONCTION = 1027 - REMONTEE, 1093 - REMONTEE            # lignes de base : 907 et 973
Y_PASTILLES = tuple(y - REMONTEE for y in (1207, 1323, 1438)); L_PAST, H_PAST = 467, 93     # centres : 1087, 1203, 1318
OPACITE_PANNEAU = 0.86


def _ease(p):
    p = min(1.0, max(0.0, p)); return 1 - (1 - p) ** 3


def _lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def _texte(texte, path, size, couleur):
    f = police(path, size); l, t, r, b = f.getbbox(texte, anchor="ls"); pad = 6
    im = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - l, pad - t), texte, font=f, fill=couleur + (255,), anchor="ls")
    return np.asarray(im).astype(np.float32) / 255.0, pad - l, pad - t      # image, x de l'origine, y de la ligne de base


def _pastille(texte, genre):
    k = 4; im = Image.new("RGBA", (L_PAST * k, H_PAST * k), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    fond = {"site": (255, 255, 255), "couleur_1": rgb(COULEUR_1), "couleur_2": rgb(COULEUR_2)}[genre]
    if genre == "site":
        d.rounded_rectangle((0, 0, L_PAST * k - 1, H_PAST * k - 1), radius=H_PAST * k // 2, fill=rgb(ENCRE) + (255,))
        e = 4 * k; d.rounded_rectangle((e, e, L_PAST * k - 1 - e, H_PAST * k - 1 - e), radius=(H_PAST * k - 2 * e) // 2, fill=fond + (255,))
    else:
        d.rounded_rectangle((0, 0, L_PAST * k - 1, H_PAST * k - 1), radius=H_PAST * k // 2, fill=fond + (255,))
    im = im.resize((L_PAST, H_PAST), Image.LANCZOS)
    size = 38 if genre == "couleur_1" else 39
    ImageDraw.Draw(im).text((L_PAST // 2, H_PAST // 2 + round(0.30 * size)), texte, font=police(P_B, size), fill=rgb(ENCRE) + (255,), anchor="ms")
    return im


def _poser(fr, calque, x, y, op=1.0):
    """pose un calque RGBA (float 0..1) sur l'image (float 0..255), coin haut gauche en (x, y)"""
    h, w = calque.shape[:2]
    x0, x1, y0, y1 = max(0, x), min(W, x + w), max(0, y), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or op <= 0: return
    sub = calque[y0 - y:y1 - y, x0 - x:x1 - x]; al = sub[..., 3:4] * op
    fr[y0:y1, x0:x1] = fr[y0:y1, x0:x1] * (1 - al) + sub[..., :3] * 255.0 * al


def rendre(montage, t0, duree, sortie, fps=FPS):
    import cv2
    n = int(round(duree * fps))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-i", montage, "-frames:v", str(n),
                            "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-an",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "12", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    hb, jo, bv = _HAUT_1, _JONCTION, _BAS_2
    Y = np.arange(H, dtype=np.float32)[:, None]
    c1 = np.array(rgb(COULEUR_1), np.float32); c2 = np.array(rgb(COULEUR_2), np.float32)
    nom, nx, nb = _texte(NOM, P_XB, 95, rgb(ENCRE)); fon, fx, fb = _texte(FONCTION, P_M, 34, rgb(ENCRE))
    wn = police(P_XB, 95).getlength(NOM); wf = police(P_M, 34).getlength(FONCTION)
    past = [_pastille(t, g) for t, g in PASTILLES]
    D = 820.0
    for i in range(n):
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3: break
        fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32); t = i / fps
        beta = _lisse((t - 0.45) / 0.40)                                   # flou de l'arrière-plan
        if beta > 0:
            fl = cv2.GaussianBlur(cv2.resize(fr, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6.0)
            fr = fr * (1 - beta) + cv2.resize(fl, (W, H), interpolation=cv2.INTER_CUBIC) * beta
        ob, ov, op = D * (1 - _ease(t / 0.75)), D * (1 - _ease((t - 0.06) / 0.75)), D * (1 - _ease((t - 0.12) / 0.75))
        sb, sv = 0.06 + 0.94 * _ease(t / 0.60), 0.06 + 0.94 * _ease((t - 0.06) / 0.60)
        if t >= 0.12:                                                      # panneau blanc
            m = np.clip(Y - (bv + op) + 0.5, 0, 1)[..., None] * OPACITE_PANNEAU * min(1.0, (t - 0.12) / 0.10)
            fr = fr * (1 - m) + 255.0 * m
        if t >= 0.06:                                                      # vague 2
            bas = bv + ov; haut = bas - sv * (bv - jo) - 2
            m = (np.clip(Y - haut + 0.5, 0, 1) * np.clip(bas - Y + 0.5, 0, 1))[..., None]
            fr = fr * (1 - m) + c2 * m
        bas = jo + ob; haut = bas - sb * (jo - hb)                         # vague 1
        m = (np.clip(Y - haut + 0.5, 0, 1) * np.clip(bas - Y + 0.5, 0, 1))[..., None]
        fr = fr * (1 - m) + c1 * m
        an = _lisse((t - 0.62) / 0.28)
        if an > 0: _poser(fr, nom, int(round(W / 2 - wn / 2 - nx)), int(round(Y_NOM - nb + 26 * (1 - _ease((t - 0.62) / 0.32)))), an)
        af = _lisse((t - 0.82) / 0.28)
        if af > 0: _poser(fr, fon, int(round(W / 2 - wf / 2 - fx)), Y_FONCTION - fb, af)
        for k, im in enumerate(past):
            u = t - (1.00 + 0.14 * k)
            if u <= 0: continue
            s = 0.30 + 0.78 * _ease(u / 0.13) if u < 0.13 else max(1.0, 1.08 - 0.08 * (u - 0.13) / 0.09)
            c = im if abs(s - 1) < 1e-3 else im.resize((max(2, int(round(L_PAST * s))), max(2, int(round(H_PAST * s)))), Image.LANCZOS)
            a = np.asarray(c).astype(np.float32) / 255.0
            _poser(fr, a, W // 2 - a.shape[1] // 2, Y_PASTILLES[k] - a.shape[0] // 2, min(1.0, u / 0.06))
        enc.stdin.write(np.clip(fr + 0.5, 0, 255).astype(np.uint8).tobytes())
    dec.stdout.close(); dec.wait(); enc.stdin.close(); enc.wait()
    return n / fps


if __name__ == "__main__":
    d = rendre(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4])
    print(f"signature de fin : {d:.2f}s -> {sys.argv[4]}")
