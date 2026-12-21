"""Pose l'ouverture et la signature en vagues (calques de rendre.py) sur un montage, avec leurs bruitages.

Usage :
  python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2
  (le nombre après @ : l'instant du montage, en secondes, où le calque démarre ; l'un ou l'autre peut manquer)
  --calque compteur.mov@22.36 : un calque transparent de plus (compteur, pastille), posé sans bruitage ; option répétable.
  Un compteur se pose ainsi dans le même encodage que l'ouverture et la signature, au lieu d'en ajouter un avec episode.py.

Sous la signature, le plan continue de jouer et se floute de 0,45 à 0,85 s après son départ, comme avec serie/fin.py.
Bruitages du kit (whoosh, pops, un toc quand le ballon touche la vague, puis un toc et un pop quand il retombe sur la
pastille de l'appel) ; --sans-ballon si le calque n'en a pas ; --saut si la signature sans ballon finit par le saut de la
pastille (rendre.py fin --fermeture saut) : le pop de ce saut est gardé ; --ceinture si une ceinture tombe sur la pastille
(rendre.py fin --fermeture ceinture) : un souffle pendant sa chute, puis le toc et le pop du contact.
Le son est remis à -14 LUFS, l'image en H.264 CRF 18, puis le fichier est nettoyé (aucun nom d'encodeur)."""
import argparse
import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
# (fichier, instant en secondes depuis le départ du calque, volume[, "ballon"[, "saut"]]) ; "ballon" : son qui n'existe qu'avec
# le ballon ; "saut" : gardé aussi sans ballon quand la pastille de l'appel saute seule (fermeture « saut ») ; "ceinture" : gardé
# aussi quand c'est une ceinture qui tombe sur la pastille (fermeture « ceinture »). Voir a_poser().
SONS_OUVERTURE = [("whoosh-2.wav", 0.00, 0.8), ("pop-1.wav", 0.18, 0.7), ("toc-1.wav", 0.62, 0.9, "ballon"), ("whoosh-1.wav", 1.40, 0.6)]
SONS_FIN = [("whoosh-3.wav", 0.00, 0.8), ("pop-1.wav", 1.00, 0.6), ("toc-1.wav", 1.02, 1.0, "ballon"), ("pop-2.wav", 1.14, 0.6), ("pop-1.wav", 1.28, 0.6),
            ("toc-1.wav", 2.20, 1.0, "ballon", "ceinture"), ("pop-1.wav", 2.215, 0.9, "ballon", "saut", "ceinture")]   # le ballon retombe sur la pastille, qui saute
SONS_CEINTURE = [("whoosh-1.wav", 1.42, 0.45)]   # fermeture « ceinture » seulement : le souffle de la chute (elle entre dans l'image vers 1,4 s)
# Un toc tombe sur l'instant donné : toc-1.wav a son coup à 0,128 s du début du fichier et un second coup, plus faible, à 0,33 s.
# Le fichier est donc avancé de 0,128 s et coupé à 0,30 s (mesuré sur un rendu ; avant, le toc s'entendait quatre images après le contact).
TOC_ATTAQUE, TOC_COUPE = 0.128, 0.30


def a_poser(son, sans_ballon=False, saut=False, ceinture=False):
    """Vrai si ce son de la table se pose. sans_ballon : le calque n'a pas de ballon ; saut : il n'en a pas non plus, mais la
    pastille de l'appel saute seule (fermeture « saut ») et garde son pop ; ceinture : une ceinture tombe sur la pastille
    (fermeture « ceinture »), qui garde le toc et le pop du contact."""
    etiquettes = son[3:]
    if "ballon" not in etiquettes or not (sans_ballon or saut or ceinture):
        return True
    return (saut and "saut" in etiquettes) or (ceinture and "ceinture" in etiquettes)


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
    p.add_argument("--calque", action="append", default=[], help="calque transparent de plus, FICHIER@T, sans bruitage ; répétable")
    p.add_argument("--crf", type=int, default=18, help="qualité de l'image ; 19 ou 20 au-delà de 2 min 45, pour rester sous 400 Mo")
    p.add_argument("--image", help="fichier déjà posé dont l'image est reprise telle quelle : seul le son est refait (retouche de son, sans réencoder)")
    p.add_argument("--sans-ballon", action="store_true")
    p.add_argument("--saut", action="store_true", help="signature sans ballon rendue avec --fermeture saut : garde le pop du saut")
    p.add_argument("--ceinture", action="store_true", help="signature rendue avec --fermeture ceinture : souffle de la chute, toc et pop du contact")
    a = p.parse_args()
    ouv, fin = calque(a.ouverture), calque(a.fin)
    plus = [calque(c) for c in a.calque]
    if not ouv and not fin and not plus:
        sys.exit("rien à poser : --ouverture, --fin et/ou --calque")
    duree, a_du_son = sonde(a.montage)
    sons = dossier_sons()

    entrees = ["-i", a.montage]
    n = 1
    graphe, v = [], "[0:v]"
    if fin:
        t0 = fin[1]
        # Le plan flouté vient d'une seconde lecture du montage, ouverte à t0. Avec split puis trim, ffmpeg gardait en mémoire
        # toutes les images d'avant t0 (6 Go pour 37 s en 1080 x 1920 : processus tué le 6/12/2026).
        entrees += ["-ss", "%.3f" % t0, "-i", a.montage]
        graphe.append("[%d:v]setpts=PTS-STARTPTS,gblur=sigma=18,format=yuva420p,"
                      "fade=t=in:st=0.45:d=0.40:alpha=1,setpts=PTS+%.3f/TB[flou]" % (n, t0))
        graphe.append("%s[flou]overlay=eof_action=pass:format=auto[vf]" % v)
        v = "[vf]"
        n += 1
    for c, nom in [(c, "c%d" % k) for k, c in enumerate(plus)] + [(ouv, "o"), (fin, "f")]:
        if not c:
            continue
        entrees += ["-itsoffset", "%.3f" % c[1], "-i", c[0]]
        # La signature tient sa dernière image jusqu'au bout du montage : un plan de fin plus long qu'elle d'une image
        # finissait sur une image sans signature (vu le 10/12/2026). L'ouverture, elle, laisse la place à la suite.
        graphe.append("%s[%d:v]overlay=eof_action=%s:format=auto[v%s]" % (v, n, "repeat" if nom == "f" else "pass", nom))
        v = "[v%s]" % nom
        n += 1
    graphe.append("%sformat=yuv420p[vout]" % v)
    debut_son = len(graphe)

    pistes = []
    if a_du_son:
        pistes.append("[0:a]")
    else:
        graphe.append("anullsrc=r=48000:cl=stereo,atrim=0:%.3f[silence]" % duree)
        pistes.append("[silence]")
    journal = []   # repères des bruitages posés, pour outils/oreilles.py synchro
    for c, liste in ((ouv, SONS_OUVERTURE), (fin, SONS_FIN + (SONS_CEINTURE if a.ceinture else []))):
        if not c:
            continue
        for son in liste:
            fichier, dec, vol = son[:3]
            if not a_poser(son, a.sans_ballon, a.saut, a.ceinture):
                continue
            entrees += ["-i", os.path.join(sons, fichier)]
            toc = fichier.startswith("toc")
            journal.append({"t": round(c[1] + dec, 4), "role": fichier.split("-")[0], "fichier": fichier,
                            "dossier": os.path.abspath(sons), "ancre": TOC_ATTAQUE if toc else 0.0, "debut": 0.0,
                            "fin": TOC_COUPE if toc else None, "gain": vol, "etape": "hyperframes/poser.py"})
            coupe = ""
            if toc:
                dec -= TOC_ATTAQUE
                coupe = "atrim=0:%.2f,afade=t=out:st=%.2f:d=0.06," % (TOC_COUPE, TOC_COUPE - 0.06)
            ms = max(0, int(round((c[1] + dec) * 1000)))
            graphe.append("[%d:a]aresample=48000,%sadelay=%d|%d,volume=%.2f[s%d]" % (n, coupe, ms, ms, vol, n))
            pistes.append("[s%d]" % n)
            n += 1
    graphe.append("%samix=inputs=%d:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]"
                  % ("".join(pistes), len(pistes)))

    tmp = a.sortie + ".tmp.mp4"
    image = ["-map", "[vout]"]
    codage = ["-c:v", "libx264", "-preset", "medium", "-crf", str(a.crf), "-r", "30",
              "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    if a.image:                                              # seul le son change : l'image vient du fichier déjà posé
        d2, _ = sonde(a.image)
        if abs(d2 - duree) > 0.04:
            sys.exit("--image : %.3f s contre %.3f s pour le montage, l'image et le son ne vont pas ensemble" % (d2, duree))
        graphe = graphe[debut_son:]
        entrees += ["-i", a.image]
        image, codage = ["-map", "%d:v" % n], ["-c:v", "copy"]
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrees + ["-filter_complex", ";".join(graphe)] + image +
                   ["-map", "[aout]", "-t", "%.3f" % duree] + codage + [
                    "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact", tmp], check=True)
    # nettoyage : ni nom d'encodeur ni métadonnées d'outil dans le fichier livré
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-map", "0", "-c", "copy", "-map_metadata", "-1",
                    "-map_metadata:s", "-1", "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
                    "-fflags", "+bitexact", "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", a.sortie],
                   check=True)
    os.remove(tmp)
    ecrire_journal(a.montage, a.sortie, journal)
    print("posé : %s -> %s" % (", ".join([k for k, c in (("ouverture", ouv), ("fin", fin)) if c] + [os.path.basename(c[0]) for c in plus]), a.sortie))


def ecrire_journal(montage, sortie, reperes):
    """Journal des bruitages à côté de la sortie (NOM.bruitages.json), lu par outils/oreilles.py synchro : celui du
    montage s'il en a un (même temps), plus les sons posés ici."""
    base = os.path.splitext(montage)[0] + ".bruitages.json"
    d = json.load(open(base, encoding="utf-8")) if os.path.exists(base) else {"reperes": []}
    d.setdefault("note", "Journal des bruitages posés, lu par outils/oreilles.py synchro : un repère par son.")
    d["reperes"] = sorted(d["reperes"] + reperes, key=lambda r: r["t"])
    with open(os.path.splitext(sortie)[0] + ".bruitages.json", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")


if __name__ == "__main__":
    main()
