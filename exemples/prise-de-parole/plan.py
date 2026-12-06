"""Plan d'exemple pour une prise de parole en selfie (vidéo verticale 1080x1920).
Copier ce fichier à côté de source.mp4, puis remplacer les temps (en secondes de la vidéo source, lus dans words.txt
et scenes.json) et tous les textes. Rendu : voir le README ou skills/montage-reels/SKILL.md."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))

PLAN = {
    "name": "v1", "output": "Ma_video",
    "source": f"{HERE}/source.mp4", "fps": 30, "size": (1080, 1920),
    # Coupe des silences et zooms alternés. Supprimer cette section pour garder la source intacte.
    "cut": {"min_silence": 0.62, "keep_before": 0.22, "keep_after": 0.16, "zoom": 1.14, "zoom_every": 7.0,
            "manual": []},                               # hésitations à couper : [(début, fin), ...]
    "protect": [],                                       # inserts (photo, extrait) : [(début, fin), ...]
    "nozoom": [(0.0, 5.0)],
    "face": (540, 640),                                  # point du visage où ancrer les zooms
    "hook": {"t0": 0.25, "t1": 1.95, "title": "TITRE D'ACCROCHE", "sub": "le sujet en quelques mots"},
    "name_card": {"t0": 2.5, "t1": 6.0, "name": "Prénom Nom", "role": "Fonction"},
    "behind": [(8.0, 11.5, "MOT-CLÉ", 260)],             # (début, fin, texte, taille) : passe derrière la tête
    "tags": [("Premier point", 7.0, 20.0), ("Deuxième point", 20.2, 34.0)],
    "lower_thirds": [(12.0, 15.5, "Une phrase forte, telle qu'elle a été dite")],
    "captions": True,
    "corrections": [],                                   # ("sub", t0, t1, "mot entendu", "mot dit"), ("replace", t0, t1, "texte")
    "progress_bar": True,
    "end_card": {"dur": 4.0, "title": "Titre de fin", "sub": "Une dernière phrase", "lines": ["@votre.compte", "votre-site.fr"]},
}
