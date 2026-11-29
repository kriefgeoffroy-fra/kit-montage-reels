"""Ouverture resserrée : pendant que le ballon vole, le cadre se resserre sur le panier (même plan, pas de coupe), puis se rouvre
quand la caméra revient sur le tireur. Fond pris dans l'image 4K (net à 2x), zones retouchées prises dans le plan corrigé en 1080p."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import numpy as np, cv2, pickle, sys, subprocess
sys.path.insert(0, f"{TRAVAIL}/vfx")
from base import fr, T, from_ref
W, H = 1080, 1920
K0, N4 = 39, 60                       # images 4K disponibles : morceau 39..98, soit plan 66..125
I0 = K0 + 27
RES = pickle.load(open(f"{TRAVAIL}/vfx/resultat.pkl", "rb"))
F4 = np.memmap(f"{TRAVAIL}/vfx/piece/hook4k.bgr", dtype=np.uint8, mode="r", shape=(N4, 2 * H, 2 * W, 3))
ZMAX, AX, AY = 2.5, 1.0, 0.20        # cadre resserré : collé à droite, panier vers 42 % de la hauteur
def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)
def zoom(i):
    if i <= 66: return 1.0
    if i < 88: return 1.0 + (ZMAX - 1.0) * lisse((i - 66) / 22.0)
    if i <= 113: return ZMAX
    if i < 125: return ZMAX - (ZMAX - 1.0) * lisse((i - 113) / 12.0)
    return 1.0
def fenetre(i):
    """fenêtre en pixels 4K entiers (x, y, largeur, hauteur)"""
    z = zoom(i); w4 = int(round(2 * W / z / 2)) * 2; h4 = int(round(w4 * H / W / 2)) * 2
    x4 = int(round((2 * W - w4) * AX)); y4 = int(round((2 * H - h4) * AY))
    return x4, y4, w4, h4
def image(i, corrige=True):
    """image resserrée ; corrige=False : le plan tel qu'il a été tourné (le ballon rate), pour le teaser"""
    if not (I0 <= i < I0 + N4) or zoom(i) == 1.0: return None
    x4, y4, w4, h4 = fenetre(i)
    roi = F4[i - I0][y4:y4 + h4, x4:x4 + w4]
    B = cv2.resize(roi, (W, H), interpolation=cv2.INTER_AREA if w4 > W else cv2.INTER_CUBIC).astype(np.float32)
    if corrige and i in RES and 90 <= i <= 114:
        R = RES[i].astype(np.float32); F = fr(i).astype(np.float32)
        m = (np.abs(R - F).max(2) > 3.0).astype(np.uint8)
        m = cv2.dilate(m, np.ones((7, 7), np.uint8)); m = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.0)
        s = W / (w4 / 2.0); A = np.float32([[s, 0, (0.5 - x4 / 2.0) * s - 0.5], [0, s, (0.5 - y4 / 2.0) * s - 0.5]])
        Ru = cv2.warpAffine(R, A, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        Mu = np.clip(cv2.warpAffine(m, A, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), 0, 1)[..., None]
        B = Mu * Ru + (1 - Mu) * B
    return np.clip(B, 0, 255).astype(np.uint8)
if __name__ == "__main__":
    # contrôle du calage 4K / 1080p
    def psnr(a, b):
        m = ((a.astype(np.float32) - b.astype(np.float32)) ** 2).mean(); return 10 * np.log10(255 ** 2 / max(m, 1e-9))
    for i in (66, 90, 104, 120):
        d = cv2.resize(F4[i - I0], (W, H), interpolation=cv2.INTER_AREA)
        print(i, [round(float(psnr(d, fr(i + k))), 1) for k in (-1, 0, 1)])
    cells = []
    for i in list(range(66, 126, 4)) + [103, 104, 105, 106, 107, 108]:
        im = image(i)
        if im is None: im = fr(i)
        c = cv2.resize(im, (270, 480), interpolation=cv2.INTER_AREA)
        cv2.putText(c, f"{i} z={zoom(i):.2f}", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
    cv2.imwrite(f"{TRAVAIL}/look/zoom_a.jpg", np.hstack(cells[:11]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(f"{TRAVAIL}/look/zoom_b.jpg", np.hstack(cells[11:]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print("ok")
