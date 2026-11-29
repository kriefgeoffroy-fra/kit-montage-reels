"""Rend les calques Remotion d'un épisode et les pose sur une ou plusieurs vidéos.

Usage :
  python3 outils/episode.py episodes/exemple.json VIDEO SORTIE.mp4 [VIDEO2 SORTIE2.mp4 ...] [--crf 18]

Le fichier d'épisode décrit chaque calque (instant de sa première image dans la vidéo, réglages d'un compteur
ou d'une pastille)
et les bruitages à ajouter. Les calques ne se rendent qu'une fois (out/<épisode>/<calque>), puis se posent
sur chaque vidéo : deux versions d'un même épisode (une par réseau, par exemple) ont les mêmes temps jusqu'à la fin.
"""
import argparse, json, os, sys

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ICI, "outils"))
from compteur import reglages as reglages_compteur
from pastille import reglages as reglages_pastille
from poser import poser
from rendre import rendre


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("episode")
    a.add_argument("videos", nargs="*", help="paires VIDEO SORTIE")
    a.add_argument("--crf", type=int, default=18)
    a.add_argument("--calques-seuls", action="store_true", help="rendre les calques sans les poser")
    x = a.parse_args()
    if len(x.videos) % 2 and not x.calques_seuls:
        sys.exit("donner les vidéos par paires : VIDEO SORTIE")
    ep = json.load(open(x.episode, encoding="utf-8"))
    nom = os.path.splitext(os.path.basename(x.episode))[0]
    dossier = os.path.join(ICI, "out", nom)
    os.makedirs(dossier, exist_ok=True)
    poses = []
    for c in ep["calques"]:
        props = os.path.join(dossier, f"{c['nom']}.json")
        if "pastille" in c:
            composition, r = "PastilleSerie", reglages_pastille(**c["pastille"])
        else:
            composition, r = "CompteurSerie", reglages_compteur(**c["compteur"])
        json.dump(r, open(props, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        sortie = os.path.join(dossier, c["nom"])
        rendre(composition, sortie, props)
        poses.append({"dossier": sortie, "t": c["t"]})
    if x.calques_seuls:
        return
    reg = os.path.join(dossier, "poser.json")
    json.dump({"calques": poses, "sons": ep.get("sons", [])}, open(reg, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for video, sortie in zip(x.videos[::2], x.videos[1::2]):
        poser(video, reg, sortie, x.crf)


if __name__ == "__main__":
    main()
