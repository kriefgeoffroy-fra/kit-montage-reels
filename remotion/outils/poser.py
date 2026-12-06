"""Pose des calques Remotion sur une vidéo, et ajoute leurs bruitages.

Usage :
  python3 outils/poser.py VIDEO calques.json SORTIE.mp4 [--crf 18]

calques.json :
  {"calques": [{"dossier": "out/compteur", "t": 12.5}],          t : instant de la vidéo où tombe la 1re image
   "sons": [{"t": 12.5, "role": "pop", "gain": 0.20}]}               facultatif : bruitages du kit (sfx)

Les images PNG (sRGB) sont converties en YUV avec la matrice bt709, celle des vidéos du kit : sans cela,
ffmpeg prend bt601 et les couleurs du calque se décalent. Le son d'origine est gardé tel quel s'il n'y a pas
de bruitage à ajouter. Export du kit : H.264 high, CRF 18, 30 i/s, AAC 192k, faststart, puis remux sans
métadonnées ni signature x264.
"""
import argparse, glob, json, os, subprocess, sys, tempfile
import numpy as np

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPACTS = ("boom", "pop", "tampon", "toc")


def dossier_sons():
    for d in (os.environ.get("SFX_DIR"), os.path.expanduser("~/sfx"), os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, "sons.json")):
            return d
    return None


def piste_sons(audio, sons, sr=48000):
    """audio : float32 (n, 2). Ajoute les bruitages, impact calé sur l'instant demandé, variantes à tour de rôle."""
    d = dossier_sons()
    if not d:
        sys.exit("bruitages introuvables (SFX_DIR, ~/sfx ou dossier sfx du kit)")
    cat = json.load(open(os.path.join(d, "sons.json"), encoding="utf-8"))["sons"]
    banque = {}
    for s in cat:
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(d, s["fichier"]), "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                             capture_output=True).stdout
        x = np.frombuffer(pcm, np.float32).reshape(-1, 2) * s.get("gain", 1.0)
        banque.setdefault(s["role"], []).append((x, s.get("attaque", 0.0) if s["role"] in IMPACTS else 0.0))
    vus = {}
    for e in sons:
        variantes = banque.get(e["role"])
        if not variantes:
            sys.exit(f"rôle de bruitage inconnu : {e['role']}")
        x, attaque = variantes[vus.get(e["role"], 0) % len(variantes)]
        vus[e["role"]] = vus.get(e["role"], 0) + 1
        i0 = int(round((e["t"] - attaque) * sr))
        a, i0 = max(0, -i0), max(0, i0)
        n = max(0, min(len(x) - a, len(audio) - i0))
        audio[i0:i0 + n] += x[a:a + n] * e["gain"]
    return np.clip(audio, -1, 1)


def poser(video, reglages, sortie, crf=18):
    r = json.load(open(reglages, encoding="utf-8"))
    calques, sons = r.get("calques", []), r.get("sons", [])
    tmp = tempfile.mkdtemp(prefix="poser-")
    entrees, filtres, prec = ["-i", video], [], "0:v"
    for k, c in enumerate(calques, start=1):
        images = sorted(glob.glob(os.path.join(c["dossier"], "*.png")))
        if not images:
            sys.exit(f"calque vide : {c['dossier']}")
        liste = os.path.join(tmp, f"calque{k}.txt")
        with open(liste, "w") as f:
            for im in images:
                f.write(f"file '{os.path.abspath(im)}'\nduration {1 / 30:.6f}\n")
        entrees += ["-f", "concat", "-safe", "0", "-i", liste]
        t0, t1 = c["t"], c["t"] + len(images) / 30
        filtres.append(f"[{k}:v]format=rgba,scale=out_color_matrix=bt709:out_range=tv,format=yuva420p,"
                       f"setpts=PTS-STARTPTS+{t0 - 0.0005:.5f}/TB[c{k}]")   # un rien plus tôt : la 1re image tombe sur la bonne image de la vidéo
        filtres.append(f"[{prec}][c{k}]overlay=eof_action=pass:format=yuv420:enable='between(t,{t0 - 0.001:.4f},{t1 + 0.001:.4f})'[v{k}]")
        prec = f"v{k}"
    carte = ["-map", f"[{prec}]"] if calques else ["-map", "0:v"]
    son = ["-map", "0:a?", "-c:a", "copy"]
    if sons:
        sr = 48000
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
                             capture_output=True, check=True).stdout
        audio = np.frombuffer(pcm, np.float32).reshape(-1, 2).copy()
        audio = piste_sons(audio, sons, sr)
        wav = os.path.join(tmp, "son.f32")
        audio.astype(np.float32).tofile(wav)
        entrees += ["-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", wav]
        # bitexact à l'encodage : sinon l'encodeur AAC écrit « Lavc » et sa version dans le son, que le remux laisse
        son = ["-map", f"{len(calques) + 1}:a", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", "48000", "-flags:a", "+bitexact"]
    brut = os.path.join(tmp, "brut.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y"] + entrees
    if filtres:
        cmd += ["-filter_complex", ";".join(filtres)]
    cmd += carte + son + ["-c:v", "libx264", "-preset", "fast", "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
                          "-r", "30", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                          "-movflags", "+faststart", brut]
    subprocess.run(cmd, check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", brut, "-map", "0", "-map_metadata", "-1", "-c", "copy",
                    "-bsf:v", "filter_units=remove_types=6", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
                    "-movflags", "+faststart", sortie], check=True)
    print("vidéo :", sortie)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("video")
    a.add_argument("reglages")
    a.add_argument("sortie")
    a.add_argument("--crf", type=int, default=18)
    x = a.parse_args()
    poser(x.video, x.reglages, x.sortie, x.crf)
