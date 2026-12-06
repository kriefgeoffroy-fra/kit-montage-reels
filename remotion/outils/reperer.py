"""Repère, image par image, un élément de la charte gravé dans une vidéo (pastille, compteur) : part des pixels
de sa couleur et de l'encre dans une zone. Sert à caler un calque qui doit recouvrir l'ancien élément.

Usage :
  python3 outils/reperer.py VIDEO DEBUT FIN COULEUR X0,Y0,X1,Y1

COULEUR : couleur_1, couleur_2, etiquette (charte de la série) ou RRGGBB. N'affiche que les images où les valeurs changent :
la première image non nulle est le départ de l'élément, la dernière avant le retour à zéro sa fin, un saut de la
part d'encre un changement de valeur (le nombre qui claque).

Exemples :
  python3 outils/reperer.py final.mp4 12.3 16 couleur_2 300,900,780,1160      # pastille du nombre (centre 540,1030)
  python3 outils/reperer.py final.mp4 12.3 16 couleur_1 180,1120,900,1260     # pastille du libellé (centre 540,1189)
"""
import subprocess, sys
import numpy as np

COULEURS = {"couleur_1": "4ECDC4", "couleur_2": "FF6B6B", "etiquette": "6C5CE7"}   # serie/serie.json


def rgb(h):
    h = COULEURS.get(h, h).lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)])


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    video, t0, t1, coul, zone = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4], sys.argv[5]
    x0, y0, x1, y1 = (int(v) for v in zone.split(","))
    f0 = int(t0 * 30 + 1e-6)                       # départ calé sur une image : la numérotation reste exacte
    t0 = f0 / 30
    w, h = x1 - x0, y1 - y0
    brut = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", video, "-t", f"{t1 - t0:.3f}", "-vf",
                           f"crop={w}:{h}:{x0}:{y0},scale=in_color_matrix=bt709:in_range=tv,format=rgb24", "-f", "rawvideo", "-"],
                          capture_output=True, check=True).stdout
    a = np.frombuffer(brut, np.uint8).reshape(-1, h, w, 3).astype(np.int16)
    part = (np.sqrt(((a - rgb(coul)) ** 2).sum(-1)) < 38).mean(axis=(1, 2))
    encre = (np.sqrt(((a - rgb("1A1A2E")) ** 2).sum(-1)) < 60).mean(axis=(1, 2))
    avant = None
    print("image   temps   couleur  encre")
    for k, (p, e) in enumerate(zip(part, encre)):
        v = (round(float(p), 3), round(float(e), 3))
        if v != avant:
            print(f"{f0 + k:5d} {(f0 + k) / 30:8.3f}  {v[0]:6.3f}  {v[1]:6.3f}")
        avant = v


if __name__ == "__main__":
    main()
