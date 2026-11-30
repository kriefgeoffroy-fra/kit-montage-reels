"""Réglages d'un compteur ou d'un mot qui pope de la série, pour compteur.html et pastille.html (rendre.py).

Géométrie calculée comme charte.py et les plans de la série, mêmes réglages et mêmes valeurs par défaut que les outils
Remotion qu'ils remplacent (remotion/outils/compteur.py et pastille.py) : un fichier de réglages fait
pour l'un sert à l'autre.

Usage :
  python3 reglages.py compteur reglages.json --etape 0:0:250:0.72 --libelle "ADHÉRENTS" \\
      --couleur-nombre couleur_2 --couleur-libelle couleur_1 --duree 3.0 [--fin 2.84] [options]
  python3 reglages.py pastille reglages.json --texte "12 PAR ÉQUIPE" --couleur couleur_2 --duree 1.4 \\
      [--nombre 0:0:0:12:0.5] [--cy 1130] [options]

Compteur : --etape t:de:a:duree (répétable, temps en secondes depuis le début du calque ; durée 0 = la valeur roule
en 0,2 s et arrive à t).
Pastille : --nombre LIGNE:T:DE:A:DUREE fait rouler le nombre de la ligne LIGNE de DE à A, à partir de T, en DUREE
secondes. Plusieurs lignes : séparer par \\n dans --texte.
Pour recouvrir un ancien élément gravé dans une vidéo : --marge 8 --enveloppe 0.0334 (et --depart-libelle mesuré sur
la vidéo pour un compteur). Pour un élément neuf : rien de plus, les valeurs par défaut sont celles de la série.
"""
import argparse
import json
import os

from PIL import ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))


def police():
    for d in (os.path.join(ICI, "projet", "assets", "fonts"), os.path.join(ICI, "..", "serie", "polices")):
        p = os.path.join(d, "Poppins-ExtraBold.ttf")
        if os.path.exists(p):
            return p
    raise SystemExit("Poppins-ExtraBold.ttf introuvable : lancer bash preparer.sh")


def larg(texte, size):
    b = ImageFont.truetype(police(), size).getbbox(texte)
    return b[2] - b[0]


def compteur(etapes, libelle, couleur_nombre, couleur_libelle, duree, fin=None, cx=540, cy=1030, size=150, size_libelle=74,
             rot=-3.0, rot_libelle=1.8, marge=0, depart_libelle=0.08, enveloppe=0.0, sortie=0.16, eclat=True):
    valeurs = {str(int(round(v))) for e in etapes for v in (e["de"], e["a"])}
    largeur = max(larg(v, size) for v in valeurs) + int(0.66 * size)          # compteur() des plans de la série
    sl = size_libelle
    while larg(libelle, sl) + 0.6 * sl > 980 and sl > 56:                     # pastille() de charte.py
        sl -= 4
    return {
        "etapes": etapes, "libelle": libelle, "couleurNombre": couleur_nombre, "couleurLibelle": couleur_libelle,
        "cx": cx, "cy": cy, "cyLibelle": cy + int(size * 0.73) + int(size_libelle * 0.73) - 4,
        "size": size, "sizeLibelle": sl,
        "largeur": largeur, "hauteur": int(size * 1.46),
        "largeurLibelle": larg(libelle, sl) + int(0.60 * sl), "hauteurLibelle": int(sl * 1.46),
        "rot": rot, "rotLibelle": rot_libelle, "marge": marge, "departLibelle": depart_libelle, "enveloppe": enveloppe,
        "fin": duree - sortie if fin is None else fin, "sortie": sortie, "eclat": eclat, "duree": duree,
    }


def pastille(texte, couleur, duree, cx=540, cy=1130, size=96, rot=-3.0, marge=0, enveloppe=0.0, decal_ligne=0.07,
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


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="quoi", required=True)
    c = s.add_parser("compteur")
    c.add_argument("sortie")
    c.add_argument("--etape", action="append", required=True)
    c.add_argument("--libelle", required=True)
    c.add_argument("--couleur-nombre", default="couleur_1")
    c.add_argument("--couleur-libelle", default="couleur_2")
    c.add_argument("--size", type=int, default=150)
    c.add_argument("--size-libelle", type=int, default=74)
    c.add_argument("--cy", type=int, default=1030)
    c.add_argument("--rot-libelle", type=float, default=1.8)
    c.add_argument("--depart-libelle", type=float, default=0.08)
    p = s.add_parser("pastille")
    p.add_argument("sortie")
    p.add_argument("--texte", required=True)
    p.add_argument("--couleur", default="couleur_2")
    p.add_argument("--size", type=int, default=96)
    p.add_argument("--cy", type=int, default=1130)
    p.add_argument("--nombre")
    for x in (c, p):
        x.add_argument("--duree", type=float, required=True)
        x.add_argument("--fin", type=float)
        x.add_argument("--cx", type=int, default=540)
        x.add_argument("--rot", type=float, default=-3.0)
        x.add_argument("--marge", type=int, default=0)
        x.add_argument("--enveloppe", type=float, default=0.0)
        x.add_argument("--sortie-duree", type=float, default=0.16)
        x.add_argument("--sans-eclat", action="store_true")
    x = a.parse_args()
    if x.quoi == "compteur":
        etapes = []
        for e in x.etape:
            t, de, aa, d = (float(v) for v in e.split(":"))
            etapes.append({"t": t, "de": de, "a": aa, "duree": d})
        r = compteur(etapes, x.libelle, x.couleur_nombre, x.couleur_libelle, x.duree, x.fin, x.cx, x.cy, x.size, x.size_libelle,
                     x.rot, x.rot_libelle, x.marge, x.depart_libelle, x.enveloppe, x.sortie_duree, not x.sans_eclat)
    else:
        nb = None
        if x.nombre:
            li, t, de, aa, d = x.nombre.split(":")
            nb = {"ligne": int(li), "t": float(t), "de": float(de), "a": float(aa), "duree": float(d)}
        r = pastille(x.texte.replace("\\n", "\n"), x.couleur, x.duree, x.cx, x.cy, x.size, x.rot, x.marge, x.enveloppe,
                     nombre=nb, fin=x.fin, sortie=x.sortie_duree, eclat=not x.sans_eclat)
    json.dump(r, open(x.sortie, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
