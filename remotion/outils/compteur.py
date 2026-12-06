"""Réglages d'un compteur de la série (composition CompteurSerie), géométrie calculée comme charte.py.

Usage :
  python3 outils/compteur.py reglages.json --etape 0:0:250:0.8 --libelle "LIBELLÉ" \
      --couleur-nombre couleur_1 --couleur-libelle couleur_2 --duree 3.0 [--fin 2.84] [options]

--etape t:de:a:duree  (répétable, temps en secondes depuis le début du calque ; durée 0 = la valeur roule en 0,2 s et arrive à t)
Pour recouvrir un ancien compteur gravé dans une vidéo : --marge 8 --enveloppe 0.0334 et --depart-libelle mesuré
sur la vidéo (outils/reperer.py). Pour un compteur neuf : rien de plus, les valeurs par défaut sont celles de la série.
"""
import argparse, json, os
from PIL import ImageFont

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def police():
    for d in (os.path.join(ICI, "public", "polices"), os.path.join(ICI, "..", "serie", "polices")):
        p = os.path.join(d, "Poppins-ExtraBold.ttf")
        if os.path.exists(p):
            return p
    raise SystemExit("Poppins-ExtraBold.ttf introuvable : lancer bash outils/preparer.sh")


def larg(texte, size):
    b = ImageFont.truetype(police(), size).getbbox(texte)
    return b[2] - b[0]


def reglages(etapes, libelle, couleur_nombre, couleur_libelle, duree, fin=None, cx=540, cy=1030, size=150, size_libelle=74,
             rot=-3.0, rot_libelle=1.8, marge=0, depart_libelle=0.08, enveloppe=0.0, sortie=0.16, eclat=True):
    valeurs = {str(int(round(v))) for e in etapes for v in (e["de"], e["a"])}
    largeur = max(larg(v, size) for v in valeurs) + int(0.66 * size)          # même largeur que les pastilles de serie/charte.py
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


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("sortie")
    a.add_argument("--etape", action="append", required=True)
    a.add_argument("--libelle", required=True)
    a.add_argument("--couleur-nombre", default="couleur_1")
    a.add_argument("--couleur-libelle", default="couleur_2")
    a.add_argument("--duree", type=float, required=True)
    a.add_argument("--fin", type=float)
    a.add_argument("--cx", type=int, default=540)
    a.add_argument("--cy", type=int, default=1030)
    a.add_argument("--size", type=int, default=150)
    a.add_argument("--size-libelle", type=int, default=74)
    a.add_argument("--rot", type=float, default=-3.0)
    a.add_argument("--rot-libelle", type=float, default=1.8)
    a.add_argument("--marge", type=int, default=0)
    a.add_argument("--depart-libelle", type=float, default=0.08)
    a.add_argument("--enveloppe", type=float, default=0.0)
    a.add_argument("--sortie-duree", type=float, default=0.16)
    a.add_argument("--sans-eclat", action="store_true")
    x = a.parse_args()
    etapes = []
    for e in x.etape:
        t, de, aa, d = (float(v) for v in e.split(":"))
        etapes.append({"t": t, "de": de, "a": aa, "duree": d})
    r = reglages(etapes, x.libelle, x.couleur_nombre, x.couleur_libelle, x.duree, x.fin, x.cx, x.cy, x.size, x.size_libelle,
                 x.rot, x.rot_libelle, x.marge, x.depart_libelle, x.enveloppe, x.sortie_duree, not x.sans_eclat)
    json.dump(r, open(x.sortie, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False))
