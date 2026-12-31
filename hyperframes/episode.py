"""Rend les compteurs et les mots qui popent d'un épisode avec HyperFrames, et les pose sur une ou plusieurs vidéos.

Usage :
  python3 episode.py episodes/exemple.json VIDEO SORTIE.mp4 [VIDEO2 SORTIE2.mp4 ...] [--crf 18] [--calques-seuls]

Même fichier d'épisode que l'outil Remotion qu'il remplace (remotion/outils/episode.py) : chaque calque
a son nom, l'instant de sa première image dans la vidéo (t, en secondes) et les réglages d'un compteur ou d'une
pastille (ceux de reglages.py) ; "sons" liste les bruitages du kit à ajouter (rôle, instant de l'impact, gain).
Exemples dans episodes/. Les calques ne se rendent qu'une fois (rendus/<épisode>/<calque>.mov), puis se posent sur
chaque vidéo : deux versions d'un même épisode (une par réseau, par exemple) ont les mêmes temps jusqu'à la fin.

Le son d'origine est gardé tel quel s'il n'y a pas de bruitage à ajouter, sinon il est réencodé une seule fois en
AAC 256 kb/s sans substitution de bruit. Export du kit : H.264 high, CRF 18, 30 i/s, puis remux sans métadonnées
ni signature x264. Préalable : bash preparer.sh (une fois par session)."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import reglages as R  # noqa: E402
from rendre import rendre  # noqa: E402

IMPACTS = ("boom", "pop", "tampon", "toc", "tic", "montee")


def dossier_sons():
    for d in (os.environ.get("SFX_DIR"), os.path.expanduser("~/sfx"), os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, "sons.json")):
            return d
    return None


def piste_sons(audio, sons, sr=48000, journal=None):
    """audio : float32 (n, 2). Ajoute les bruitages, impact calé sur l'instant demandé, variantes à tour de rôle.
    journal : liste facultative qui reçoit un repère par son posé (outils/oreilles.py synchro)."""
    d = dossier_sons()
    if not d:
        sys.exit("bruitages introuvables (SFX_DIR, ~/sfx ou dossier sfx du kit)")
    banque = {}
    for s in json.load(open(os.path.join(d, "sons.json"), encoding="utf-8"))["sons"]:
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(d, s["fichier"]), "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                             capture_output=True).stdout
        x = np.frombuffer(pcm, np.float32).reshape(-1, 2) * s.get("gain", 1.0)
        banque.setdefault(s["role"], []).append((x, s.get("attaque", 0.0) if s["role"] in IMPACTS else 0.0, s["fichier"]))
    vus = {}
    for e in sons:
        variantes = banque.get(e["role"])
        if not variantes:
            sys.exit("rôle de bruitage inconnu : %s" % e["role"])
        x, attaque, fichier = variantes[vus.get(e["role"], 0) % len(variantes)]
        vus[e["role"]] = vus.get(e["role"], 0) + 1
        if journal is not None:
            journal.append({"t": round(float(e["t"]), 4), "role": e["role"], "fichier": fichier, "dossier": os.path.abspath(d),
                            "ancre": round(float(attaque), 4), "gain": e["gain"], "etape": "hyperframes/episode.py"})
        i0 = int(round((e["t"] - attaque) * sr))
        a, i0 = max(0, -i0), max(0, i0)
        n = max(0, min(len(x) - a, len(audio) - i0))
        audio[i0:i0 + n] += x[a:a + n] * e["gain"]
    return np.clip(audio, -1, 1)


def poser(video, calques, sons, sortie, crf=18):
    """calques : [(fichier.mov, t)], t = instant de la vidéo où tombe la première image du calque."""
    tmp = tempfile.mkdtemp(prefix="poser-")
    entrees, filtres, prec = ["-i", video], [], "0:v"
    for k, (mov, t) in enumerate(calques, start=1):
        # un rien plus tôt : la première image du calque tombe sur la bonne image de la vidéo
        entrees += ["-itsoffset", "%.4f" % (t - 0.0005), "-i", mov]
        filtres.append("[%s][%d:v]overlay=eof_action=pass:format=auto[v%d]" % (prec, k, k))
        prec = "v%d" % k
    filtres.append("[%s]format=yuv420p[vout]" % prec)
    son = ["-map", "0:a?", "-c:a", "copy"]
    journal = []
    if sons:
        sr = 48000
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                             capture_output=True, check=True).stdout
        audio = piste_sons(np.frombuffer(pcm, np.float32).reshape(-1, 2).copy(), sons, sr, journal)
        brut_son = os.path.join(tmp, "son.f32")
        audio.astype(np.float32).tofile(brut_son)
        entrees += ["-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", brut_son]
        # bitexact à l'encodage : sinon l'encodeur AAC écrit « Lavc » et sa version dans le son, que le remux laisse
        son = ["-map", "%d:a" % (len(calques) + 1), "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", "48000",
               "-flags:a", "+bitexact"]
    brut = os.path.join(tmp, "brut.mp4")
    duree = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                           capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrees + ["-filter_complex", ";".join(filtres), "-map", "[vout]"] + son
                   + ["-t", duree, "-c:v", "libx264", "-preset", "fast", "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
                      "-r", "30", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                      "-movflags", "+faststart", brut], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", brut, "-map", "0", "-map_metadata", "-1", "-c", "copy",
                    "-bsf:v", "filter_units=remove_types=6", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
                    "-movflags", "+faststart", sortie], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    # journal des bruitages (outils/oreilles.py synchro) : celui de la vidéo d'entrée s'il existe, plus les sons posés ici
    base = os.path.splitext(video)[0] + ".bruitages.json"
    d = json.load(open(base, encoding="utf-8")) if os.path.exists(base) else {"reperes": []}
    d.setdefault("note", "Journal des bruitages posés, lu par outils/oreilles.py synchro : un repère par son.")
    d["reperes"] = sorted(d["reperes"] + journal, key=lambda r: r["t"])
    if d["reperes"]:
        json.dump(d, open(os.path.splitext(sortie)[0] + ".bruitages.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("vidéo :", sortie)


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
    dossier = os.path.join(ICI, "rendus", os.path.splitext(os.path.basename(x.episode))[0])
    os.makedirs(dossier, exist_ok=True)
    calques = []
    for c in ep["calques"]:
        if "pastille" in c:
            quoi, r = "pastille", R.pastille(**c["pastille"])
        else:
            quoi, r = "compteur", R.compteur(**c["compteur"])
        json.dump(r, open(os.path.join(dossier, c["nom"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        mov = rendre(quoi, os.path.join(dossier, c["nom"] + ".mov"), reglages=r)
        print("calque :", mov)
        calques.append((mov, float(c["t"])))
    if x.calques_seuls:
        return
    for video, sortie in zip(x.videos[::2], x.videos[1::2]):
        poser(video, calques, ep.get("sons", []), sortie, x.crf)


if __name__ == "__main__":
    main()
