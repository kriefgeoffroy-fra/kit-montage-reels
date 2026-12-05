"""Exemple d'épisode à la charte de la série (serie.json). Les temps sont ceux du montage, calculés depuis timemap.json,
que assemble.py écrit à partir de edl.py. Tous les textes sont à remplacer, puis à relire avant le rendu."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERIE_DIR = os.environ.get("SERIE") or next(d for d in (os.path.join(HERE, "..", "serie"), os.path.join(HERE, ".."))
                                           if os.path.exists(os.path.join(d, "charte.py")))
sys.path.insert(0, SERIE_DIR)
import charte as C
import fin as FIN

TM = json.load(open(f"{HERE}/timemap.json"))
SEG = {s["id"]: s for s in TM["segs"]}
MAIN_T = TM["main"]


def T(seg, src=None, off=None):
    """instant du montage : temps src du rush source dans le segment seg, ou décalage off depuis son début"""
    s = SEG[seg]
    return round(s["out_a"] + (off if off is not None else src - s["a"]), 3)


def E(seg):
    return SEG[seg]["out_b"]


# ------------------------------------------------------------------ textes incrustés
NOM = C.NOM_SERIE
TITRE = [("TITRE", 150), ("EN GRAND", 300)]
CARTONS = [   # (début, fin, nom, fonction)
    (T("intro", off=0.9), T("intro", 35.0), "Prénom Nom", "Fonction"),
    (T("rep1", 61.8), T("rep2", 72.3), "Prénom Nom", "Fonction de l'invité"),
]
POPS = [      # (instant, durée, texte, y, couleur) : pastilles aux deux couleurs de la série
    (T("hook", 5.5), 1.5, "MOT-CLÉ", 1130, C.COULEUR_2),
    (T("rep2", 80.4), 1.2, "DEUX\nLIGNES", 1090, C.COULEUR_1),
]
DERRIERE = [  # mots-clés qui passent derrière les têtes, au centre quand ils sont prononcés
    dict(t0=T("intro", 41.0), t1=T("intro", 44.6), texte="MOT-CLÉ", size=200, y=440, cle="intro_mot"),
]
TAGS = [      # chapitres
    ("Chapitre 1", T("rep1", off=0.3), E("rep2") - 0.08),
    ("Chapitre 2", T("suite1", off=0.2), E("suite2") - 0.08),
]
LISTE = [     # liste qui s'empile au rythme de la voix
    ("Première ligne", T("suite1", 121.8)),
    ("Deuxième ligne", T("suite2", 130.3)),
    ("Troisième ligne", T("suite2", 135.2)),
]

t_titre = T("title", off=0.0)
T_FIN = round((round(SEG["fin"]["out_a"] * 30) + 8) / 30, 4)          # la signature démarre 8 images après le début du plan de fin
PLAN = {
    "name": "ep", "output": "Episode_exemple",
    "source": f"{HERE}/source_edit.mov", "fps": 30, "size": (1080, 1920),
    "clip_end": MAIN_T, "crf": 20,
    "behind": DERRIERE,
    "fin": {"t0": T_FIN, "dur": round(MAIN_T - T_FIN, 4)},
    "captions": True, "caption_y": 1400, "caption_px": 58, "caption_hl": C.COULEUR_2,
    "captions_low": [(c[0] - 0.1, c[1] + 0.1) for c in CARTONS], "caption_y_low": C.Y_SOUS_TITRES_CARTON,   # au-dessus du carton
    "corrections": [], "caption_stops": [E("hook"), E("suite2")],          # pas de sous-titre qui déborde sur le titre ni sur le plan de fin
    "progress_bar": True, "bar_color": C.COULEUR_2, "bar_end": SEG["fin"]["out_a"],
    "sfx": [(t_titre + 0.12, "whoosh", 0.26), (t_titre + 0.50, "pop", 0.30)]
           + [(p[0], "pop", 0.26) for p in POPS]
           + [(T_FIN + 0.05, "whoosh", 0.24)] + [(T_FIN + 1.02 + 0.14 * k, "pop", 0.16) for k in range(3)],
}


def extra(a, m, MAIN, TOTAL):
    C.titre(a, t_titre + 0.12, E("title") - 0.05, NOM, TITRE, y=300)
    for c in CARTONS: C.carton_nom(a, *c)          # haut à C.Y_CARTON (1240), dans la zone utile d'Instagram
    for t, dur, texte, y, coul in POPS: C.pastille(a, t, dur, texte, 540, y, couleur=coul)
    for texte, t0, t1 in TAGS: C.chapitre(a, t0, t1, texte)
    C.liste(a, LISTE, E("suite2") - 0.1)


if __name__ == "__main__":
    # liste des textes incrustés, à relire avant le rendu
    lignes = [NOM] + [t[0] for t in TITRE] + [c[2] for c in CARTONS] + [c[3] for c in CARTONS] + [p[2].replace("\n", " ") for p in POPS] \
             + [d["texte"] for d in DERRIERE] + [t[0] for t in TAGS] + [l[0] for l in LISTE] + [FIN.NOM, FIN.FONCTION] + [p[0] for p in FIN.PASTILLES]
    open(f"{HERE}/textes.txt", "w", encoding="utf-8").write("\n".join(lignes) + "\n")
    print("\n".join(lignes))
