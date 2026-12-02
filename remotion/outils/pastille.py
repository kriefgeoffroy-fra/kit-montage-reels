"""Réglages d'un mot qui pope de la série (composition PastilleSerie), géométrie calculée comme pastille() de charte.py.

Usage :
  python3 outils/pastille.py reglages.json --texte "12 PAR GROUPE" --couleur couleur_2 --duree 1.4 \
      [--nombre 0:0:0:12:0.5] [--cy 1130] [options]

--nombre LIGNE:T:DE:A:DUREE fait rouler le nombre de la ligne LIGNE de DE à A, à partir de T (secondes depuis
le début du calque), en DUREE secondes. Plusieurs lignes : séparer par \\n dans --texte.
Pour recouvrir un ancien mot gravé dans une vidéo : --marge 8 --enveloppe 0.0334.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compteur import larg


def reglages(texte, couleur, duree, cx=540, cy=1130, size=96, rot=-3.0, marge=0, enveloppe=0.0, decal_ligne=0.07,
             nombre=None, fin=None, sortie=0.16, eclat=True):
    lignes = texte.split("\n")
    while max(larg(l, size) for l in lignes) + 0.6 * size > 980 and size > 56:
        size -= 4
    h = int(size * 1.46)
    return {
        "lignes": [{"texte": l, "largeur": larg(l, size) + int(0.60 * size)} for l in lignes],
        "hauteur": h, "pas": int(h * 0.94), "couleur": couleur, "size": size, "rot": rot, "cx": cx, "cy": cy,
        "marge": marge, "enveloppe": enveloppe, "decalLigne": decal_ligne, "nombre": nombre,
        "fin": duree - sortie if fin is None else fin, "sortie": sortie, "eclat": eclat, "duree": duree,
    }


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("sortie")
    a.add_argument("--texte", required=True)
    a.add_argument("--couleur", default="couleur_2")
    a.add_argument("--duree", type=float, required=True)
    a.add_argument("--fin", type=float)
    a.add_argument("--cx", type=int, default=540)
    a.add_argument("--cy", type=int, default=1130)
    a.add_argument("--size", type=int, default=96)
    a.add_argument("--rot", type=float, default=-3.0)
    a.add_argument("--marge", type=int, default=0)
    a.add_argument("--enveloppe", type=float, default=0.0)
    a.add_argument("--nombre")
    a.add_argument("--sortie-duree", type=float, default=0.16)
    a.add_argument("--sans-eclat", action="store_true")
    x = a.parse_args()
    nb = None
    if x.nombre:
        li, t, de, aa, d = x.nombre.split(":")
        nb = {"ligne": int(li), "t": float(t), "de": float(de), "a": float(aa), "duree": float(d)}
    r = reglages(x.texte.replace("\\n", "\n"), x.couleur, x.duree, x.cx, x.cy, x.size, x.rot, x.marge, x.enveloppe,
                 nombre=nb, fin=x.fin, sortie=x.sortie_duree, eclat=not x.sans_eclat)
    json.dump(r, open(x.sortie, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False))
