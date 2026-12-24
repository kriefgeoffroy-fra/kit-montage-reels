"""Incruster une palette télé (hyperframes/palette.py) dans un épisode déjà fini, et retirer des passages pour rester sous
trois minutes. Un seul encodage de l'image et du son ; la barre de progression est redessinée d'un bout à l'autre.

  python3 serie/incruster.py plan.json            [--essai 12.0:20.0 : seulement ce passage de la sortie, pour regarder]
                                                  [--image RENDU.mp4 : l'image de ce rendu, telle quelle ; seul le son est refait]

{"source": "episode.mp4", "sortie": "Episode.mp4", "crf": 19,
 "charte": {...}, "retirer": [[31.2, 33.0], [80.5, 82.1]],
 "barre": {"couleur": "#RRVVBB", "hauteur": 7, "fin": 150.0},
 "effets": [{"type": "palette", "t": 120.0, "action": [...], "rush": {"fichier": "source_edit.mov", "debut": ..., "fps": 30}, ...}]}

Tous les instants sont ceux de la source. Une coupe tombe entre deux plans, et entre deux mots : regarder les images et le
niveau du son de part et d'autre avant. L'action se prend dans l'image montée sans habillage (« rush »), sinon les textes
gravés se rejouent avec elle. « barre » : la barre du haut, son dernier instant dans la source ; sans cette clé, l'image
n'est pas touchée. Le son de la source est repris tel quel, sans nouvelle mise à niveau : il est déjà à -14 LUFS ; celui de la
palette se règle par « gain_action », sa crête est retenue à 0,84. Le journal des bruitages ne porte que ceux de la palette.
« son » : une piste corrigée (wav) à la place du son de la source, de la même durée.
Préalable : bash hyperframes/preparer.sh."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "hyperframes"))
import effets as E                                                                       # noqa: E402

W, H, FPS, SR = E.W, E.H, E.FPS, E.SR
PAR_IMAGE = SR // FPS
CRETE = 0.84


def retenir(x, seuil=0.62):
    """Un limiteur doux : rien ne change sous le seuil, rien ne passe la crête."""
    a = np.abs(x)
    return np.where(a <= seuil, x, np.sign(x) * (seuil + (CRETE - seuil) * np.tanh((a - seuil) / (CRETE - seuil)))).astype(np.float32)


def bords(x, d=0.006):
    """Quelques millisecondes de fondu à chaque bout : aucun clic à la coupe."""
    n = min(len(x) // 2, int(d * SR))
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)[:, None]
    x[-n:] *= np.linspace(1, 0, n)[:, None]
    return x


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("--essai", help="DEBUT:FIN de la sortie, en secondes : un extrait seulement")
    p.add_argument("--image", help="un rendu déjà fait avec le même plan : son image est recopiée, seul le son est refait")
    o = p.parse_args()
    base = os.path.dirname(os.path.abspath(o.plan))
    plan = json.load(open(o.plan, encoding="utf-8"))

    def chemin(x):
        return x if os.path.isabs(x) else os.path.join(base, x)
    source, sortie = chemin(plan["source"]), chemin(plan["sortie"])
    duree, a_du_son = E.sonde(source)
    n_src = int(round(duree * FPS))
    retires = sorted((int(round(a * FPS)), int(round(b * FPS))) for a, b in plan.get("retirer", []))
    travail = tempfile.mkdtemp(prefix="incruster-")

    # les palettes, chacune préparée à part : ses images et son son
    blocs = {}
    for k, e in enumerate(plan["effets"]):
        if e["type"] != "palette":
            sys.exit("incruster.py ne pose que des palettes ; le reste passe par hyperframes/effets.py")
        import palette
        if e.get("rush"):
            e["rush"]["fichier"] = chemin(e["rush"]["fichier"])
        t = int(round(e["t"] * FPS))
        e["duree"] = palette.duree(e)
        E.preparer(e, k, travail, dict(plan.get("charte", {})), source, lambda _: 0.0)
        nb = e["_palette"].nb
        son, journal, _ = E.piste(source, False, [], nb / float(FPS), [e], E.dossier_sons())
        blocs[t] = (e, nb, retenir(son), journal)
        print("  palette à %.2f s : %d images (%.2f s)" % (e["t"], nb, nb / float(FPS)))

    # l'ordre de la sortie : (bloc ou None, image)
    ordre = []
    for n in range(n_src + 1):
        if n in blocs:
            ordre += [(n, i) for i in range(blocs[n][1])]
        if n < n_src and not any(a <= n < b for a, b in retires):
            ordre.append((None, n))
    print("sortie : %d images, %.2f s (source %.2f s)" % (len(ordre), len(ordre) / float(FPS), duree))
    barre = plan.get("barre")
    if barre:
        fin_src = int(round(barre["fin"] * FPS))
        fin = next((i for i, (b, n) in enumerate(ordre) if b is None and n >= fin_src), len(ordre))
        c = barre["couleur"].lstrip("#")
        ton, h = np.array([int(c[j:j + 2], 16) for j in (0, 2, 4)], np.float32), int(barre.get("hauteur", 7))

    def peindre(f, i, n):
        """L'ancienne barre s'efface sous le reflet des lignes d'en dessous, la nouvelle se pose à sa longueur."""
        if n is not None and n < fin_src:
            l = min(W, int(np.ceil(W * n / float(fin_src))) + 4)
            f[:h + 1, :l] = f[h + 1:2 * h + 2, :l][::-1]
        if i < fin:
            x = W * i / float(fin)
            f[:h, :int(x)] = ton
            if int(x) < W:
                f[:h, int(x)] = f[:h, int(x)] * (1 - x % 1) + ton * (x % 1)
        return f

    # le son : la source par morceaux, les blocs entre eux
    morceaux, debut = [], None
    if a_du_son or plan.get("son"):
        x = E.lire_son(chemin(plan["son"]) if plan.get("son") else source)
        x = np.vstack([x, np.zeros((max(0, n_src * PAR_IMAGE - len(x)), 2), np.float32)])
    else:
        x = np.zeros((n_src * PAR_IMAGE, 2), np.float32)
    i = 0
    while i < len(ordre):
        b, n = ordre[i]
        j = i
        while j + 1 < len(ordre) and ordre[j + 1][0] == b and ordre[j + 1][1] == ordre[j][1] + 1:
            j += 1
        s = x[n * PAR_IMAGE:(ordre[j][1] + 1) * PAR_IMAGE] if b is None else blocs[b][2][:(j - i + 1) * PAR_IMAGE]
        morceaux.append(bords(s) if 0 < i or j + 1 < len(ordre) else s)
        i = j + 1
    son = np.concatenate(morceaux)
    son[:PAR_IMAGE // 4] = (x if ordre[0][0] is None else blocs[ordre[0][0]][2])[:PAR_IMAGE // 4]       # la première image garde son attaque
    assert len(son) == len(ordre) * PAR_IMAGE, "le son et l'image n'ont pas la même durée"

    d0, d1 = 0, len(ordre)
    if o.essai:
        d0, d1 = [int(round(float(v) * FPS)) for v in o.essai.split(":")]
        d1 = min(d1, len(ordre))
        sortie = os.path.splitext(sortie)[0] + "_essai.mp4"
    if o.image:
        video = o.image
        n = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=nb_read_packets",
                                "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip().strip(",") or 0)
        if n != d1 - d0:
            sys.exit("%s a %d images, le plan en donne %d : ce n'est pas le même montage" % (video, n, d1 - d0))
    else:
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", source, "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24",
                                "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3)
        video = os.path.join(travail, "video.mp4")
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                                "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "fast",
                                "-crf", str(plan.get("crf", 19)), "-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709",
                                "-colorspace", "bt709", video], stdin=subprocess.PIPE)
        lu, img = -1, None
        for i, (b, n) in enumerate(ordre[:d1]):
            cible = n if b is None else min(b, n_src - 1)
            while lu < cible:                                     # (les images retirées se lisent aussi, sans s'écrire)
                brut = dec.stdout.read(W * H * 3)
                if len(brut) < W * H * 3:
                    sys.exit("la source s'arrête à l'image %d" % lu)
                img = np.frombuffer(brut, np.uint8).reshape(H, W, 3)
                lu += 1
            if i < d0:
                continue
            if b is None:
                f = img.copy()
                for t, (e, nb, _, _) in blocs.items():            # le volet déborde de quelques images sur le plan qui suit
                    if t <= n < t + 6 and nb + n - t < len(e["_palette"].dessus):
                        f = E.poser_palette(f.astype(np.float32), e, nb + n - t)
            else:
                f = E.poser_palette(img.astype(np.float32), blocs[b][0], n)
            f = np.clip(f + 0.5, 0, 255).astype(np.uint8) if f.dtype != np.uint8 else f
            if barre:
                f = peindre(f, i, n if b is None else None)
            enc.stdin.write(f.tobytes())
            if i % 300 == 0:
                print("  image %d / %d" % (i, d1), flush=True)
        enc.stdin.close()
        enc.wait()
        dec.kill()                                                # (un essai s'arrête avant la fin de la source)
        dec.wait()
    wav = os.path.join(travail, "son.wav")
    with wave.open(wav, "wb") as g:
        g.setnchannels(2)
        g.setsampwidth(2)
        g.setframerate(SR)
        g.writeframes((np.clip(son[d0 * PAR_IMAGE:d1 * PAR_IMAGE], -1, 1) * 32767).astype(np.int16).tobytes())
    tmp = sortie + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                    "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact", tmp], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-map", "0", "-c", "copy", "-map_metadata", "-1", "-map_metadata:s", "-1",
                    "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=", "-fflags", "+bitexact",
                    "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", sortie], check=True)
    os.remove(tmp)
    sys.path.insert(0, os.path.join(ICI, "..", "kit"))
    from vidlib import write_journal
    reperes = []
    for t, (_, _, _, journal) in blocs.items():
        de = next(i for i, (b, _) in enumerate(ordre) if b == t)
        reperes += [dict(r, t=round(r["t"] + (de - d0) / float(FPS), 4)) for r in journal]
    write_journal(os.path.splitext(sortie)[0] + ".bruitages.json", reperes, "serie/incruster.py")
    shutil.rmtree(travail, ignore_errors=True)
    print("%s : %.2f s, %.1f Mo" % (sortie, (d1 - d0) / float(FPS), os.path.getsize(sortie) / 1e6))


if __name__ == "__main__":
    main()
