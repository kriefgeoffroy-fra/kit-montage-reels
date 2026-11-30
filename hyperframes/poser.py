"""Pose l'ouverture et la signature en vagues (calques de rendre.py) sur un montage, avec leurs bruitages.

Usage :
  python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2
  (le nombre après @ : l'instant du montage, en secondes, où le calque démarre ; l'un ou l'autre peut manquer)

Sous la signature, le plan continue de jouer et se floute de 0,45 à 0,85 s après son départ, comme avec serie/fin.py.
Bruitages du kit (whoosh, pops, un toc quand le ballon touche la vague, puis un toc et un pop quand il retombe sur la
pastille de l'appel) ; --sans-ballon si le calque n'en a pas.
Le son est remis à -14 LUFS, l'image en H.264 CRF 18, puis le fichier est nettoyé (aucun nom d'encodeur)."""
import argparse
import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
# (fichier, instant en secondes depuis le départ du calque, volume[, "ballon"]) ; "ballon" : son qui n'existe qu'avec le ballon
SONS_OUVERTURE = [("whoosh-2.wav", 0.00, 0.8), ("pop-1.wav", 0.18, 0.7), ("toc-1.wav", 0.62, 0.9, "ballon"), ("whoosh-1.wav", 1.40, 0.6)]
SONS_FIN = [("whoosh-3.wav", 0.00, 0.8), ("pop-1.wav", 1.00, 0.6), ("toc-1.wav", 1.02, 1.0, "ballon"), ("pop-2.wav", 1.14, 0.6), ("pop-1.wav", 1.28, 0.6),
            ("toc-1.wav", 2.20, 1.0, "ballon"), ("pop-1.wav", 2.215, 0.9, "ballon")]      # le ballon retombe sur la pastille, qui saute
# Un toc tombe sur l'instant donné : toc-1.wav a son coup à 0,128 s du début du fichier et un second coup, plus faible, à 0,33 s.
# Le fichier est donc avancé de 0,128 s et coupé à 0,30 s (mesuré le 30/11/2026 ; avant, le toc s'entendait quatre images après le contact).
TOC_ATTAQUE, TOC_COUPE = 0.128, 0.30


def dossier_sons():
    for d in (os.environ.get("SFX"), os.path.expanduser("~/sfx"), os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, "whoosh-1.wav")):
            return d
    sys.exit("bruitages introuvables (~/sfx ou le dossier sfx du kit)")


def sonde(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", f],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    return float(d["format"]["duration"]), any(s.get("codec_type") == "audio" for s in d.get("streams", []))


def calque(texte):
    if not texte:
        return None
    f, _, t = texte.rpartition("@")
    if not f or not os.path.exists(f):
        sys.exit("calque introuvable : " + texte)
    return os.path.abspath(f), float(t)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("montage"); p.add_argument("sortie")
    p.add_argument("--ouverture"); p.add_argument("--fin")
    p.add_argument("--sans-ballon", action="store_true")
    a = p.parse_args()
    ouv, fin = calque(a.ouverture), calque(a.fin)
    if not ouv and not fin:
        sys.exit("rien à poser : --ouverture et/ou --fin")
    duree, a_du_son = sonde(a.montage)
    sons = dossier_sons()

    entrees = ["-i", a.montage]
    n = 1
    graphe, v = [], "[0:v]"
    if fin:
        t0 = fin[1]
        graphe.append("%ssplit=2[base][q]" % v)
        graphe.append("[q]trim=start=%.3f,setpts=PTS-STARTPTS,gblur=sigma=18,format=yuva420p,"
                      "fade=t=in:st=0.45:d=0.40:alpha=1,setpts=PTS+%.3f/TB[flou]" % (t0, t0))
        graphe.append("[base][flou]overlay=eof_action=pass:format=auto[vf]")
        v = "[vf]"
    for c, nom in ((ouv, "o"), (fin, "f")):
        if not c:
            continue
        entrees += ["-itsoffset", "%.3f" % c[1], "-i", c[0]]
        graphe.append("%s[%d:v]overlay=eof_action=pass:format=auto[v%s]" % (v, n, nom))
        v = "[v%s]" % nom
        n += 1
    graphe.append("%sformat=yuv420p[vout]" % v)

    pistes = []
    if a_du_son:
        pistes.append("[0:a]")
    else:
        graphe.append("anullsrc=r=48000:cl=stereo,atrim=0:%.3f[silence]" % duree)
        pistes.append("[silence]")
    for c, liste in ((ouv, SONS_OUVERTURE), (fin, SONS_FIN)):
        if not c:
            continue
        for son in liste:
            fichier, dec, vol = son[:3]
            if a.sans_ballon and "ballon" in son[3:]:
                continue
            entrees += ["-i", os.path.join(sons, fichier)]
            coupe = ""
            if fichier.startswith("toc"):
                dec -= TOC_ATTAQUE
                coupe = "atrim=0:%.2f,afade=t=out:st=%.2f:d=0.06," % (TOC_COUPE, TOC_COUPE - 0.06)
            ms = max(0, int(round((c[1] + dec) * 1000)))
            graphe.append("[%d:a]aresample=48000,%sadelay=%d|%d,volume=%.2f[s%d]" % (n, coupe, ms, ms, vol, n))
            pistes.append("[s%d]" % n)
            n += 1
    graphe.append("%samix=inputs=%d:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]"
                  % ("".join(pistes), len(pistes)))

    tmp = a.sortie + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrees + ["-filter_complex", ";".join(graphe),
                    "-map", "[vout]", "-map", "[aout]", "-t", "%.3f" % duree,
                    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "30",
                    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                    "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact", tmp], check=True)
    # nettoyage : ni nom d'encodeur ni métadonnées d'outil dans le fichier livré
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-map", "0", "-c", "copy", "-map_metadata", "-1",
                    "-map_metadata:s", "-1", "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
                    "-fflags", "+bitexact", "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", a.sortie],
                   check=True)
    os.remove(tmp)
    print("posé : %s -> %s" % (", ".join(k for k, c in (("ouverture", ouv), ("fin", fin)) if c), a.sortie))


if __name__ == "__main__":
    main()
