"""Refait la signature de fin d'un épisode déjà monté sans réencoder le reste de la vidéo.

remplacer.py repasse tout l'épisode dans l'encodeur, image et son : une génération de plus à chaque retouche. Ici, seule la
fin est refaite : l'image à partir de la dernière image clé avant la signature (quelques images du plan de fin, puis la
signature), le son sur les seules trames AAC qui reçoivent un bruitage. Tout le reste est recopié octet pour octet.

Ce que fait le script :
1. cherche la dernière image clé avant la signature (K) et décode la fin de la vidéo à partir d'elle ;
2. refait les images de la signature comme remplacer.py : la dernière image propre (depart - 1), figée et floutée de 0,45 à
   0,85 s comme serie/fin.py, le calque de rendre.py par-dessus, sa dernière image tenue jusqu'au bout ;
3. encode cette fin avec les mêmes paramètres que la vidéo (le script compare les en-têtes SPS et PPS et s'arrête s'ils
   diffèrent : c'est ce qui permet de la raccorder sans rien toucher d'autre) et la met à la suite des paquets d'origine ;
4. ajoute les bruitages au son décodé, l'encode, et ne prend dans ce nouvel encodage que les trames qui couvrent les
   bruitages, deux trames de marge de chaque côté ;
5. vérifie : paquets de l'image identiques avant K, mêmes horodatages que l'original, décodage complet sans erreur, images
   de la fin fidèles à ce qui a été fabriqué, trames du son identiques hors des trames refaites, son décodé identique à
   l'échantillon près hors de ces trames et de leurs voisines.

Usage :
  python3 refaire_fin.py VIDEO.mp4 SORTIE.mp4 --calque fin.mov --depart 3600
          [--son toc-1.wav:2.072:0.5:0.30 --son pop-1.wav:2.215:0.6] [--crf 15]
  depart : première image de l'ancienne signature, à repérer à l'image près.
  --son FICHIER:DECALAGE:VOLUME[:COUPE] : bruitage du kit, décalage en secondes depuis le départ de la signature, volume,
  durée gardée. Sans --son, ceux du rebond sur la pastille : le premier coup du toc à 2,2 s (le coup est à 0,128 s du début
  du fichier) et un pop juste après. Les bruitages de l'ancienne signature restent dans le son.
Sortie : un rapport JSON ; le script s'arrête en erreur si un contrôle est en défaut."""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import remplacer as R                                                   # mêmes conversions, même fond, mêmes bruitages

W, H, FPS, SR, TAILLE = R.W, R.H, R.FPS, R.SR, R.TAILLE
N = 1024                                                                # échantillons par trame AAC
AAC = ["-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact"]
MUX = ["-map_metadata", "-1", "-map_metadata:s", "-1", "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
       "-fflags", "+bitexact", "-movflags", "+faststart"]
SONS_REBOND = ["toc-1.wav:2.072:0.5:0.30", "pop-1.wav:2.215:0.6"]


def ff(*args, **kw):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True, **kw).stdout


def paquets(f):
    """Les paquets de l'image dans l'ordre du fichier : (pts, dts, image clé)."""
    t = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts,dts,flags", "-of", "csv=p=0", f],
                       capture_output=True, text=True, check=True).stdout
    out = []
    for ligne in t.splitlines():
        c = ligne.split(",")
        if len(c) >= 3:
            out.append((int(c[0]), int(c[1]), c[2].startswith("K")))
    return out


def entetes(f):
    """SPS et PPS de la boîte avcC d'un MP4."""
    b = open(f, "rb").read()
    i = b.find(b"avcC")
    if i < 0:
        sys.exit("pas d'en-tête H.264 (avcC) dans " + f)
    boite = b[i + 4:i - 4 + struct.unpack(">I", b[i - 4:i])[0]]
    p, sps, pps = 6, [], []
    for _ in range(boite[5] & 0x1F):
        n = struct.unpack(">H", boite[p:p + 2])[0]; sps.append(boite[p + 2:p + 2 + n]); p += 2 + n
    k = boite[p]; p += 1
    for _ in range(k):
        n = struct.unpack(">H", boite[p:p + 2])[0]; pps.append(boite[p + 2:p + 2 + n]); p += 2 + n
    return sps, pps


def empreintes(f, flux):
    """Une ligne framemd5 par paquet du flux, recopié sans décodage."""
    t = ff("-i", f, "-map", "0:%s:0" % flux, "-c", "copy", "-f", "framemd5", "-").decode()
    return [ligne for ligne in t.splitlines() if not ligne.startswith("#")]


def images(f, k0, n):
    """n images yuv420p à partir de l'image k0 (une image clé), en octets."""
    b = ff("-ss", "%.6f" % (k0 / FPS - 0.004), "-i", f, "-map", "0:v:0", "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "yuv420p", "-")
    if len(b) != n * TAILLE:
        sys.exit("images lues : %d au lieu de %d" % (len(b) // TAILLE, n))
    return [b[i * TAILLE:(i + 1) * TAILLE] for i in range(n)]


def psnr(a, b):
    x = np.frombuffer(a, np.uint8, W * H).astype(np.float64); y = np.frombuffer(b, np.uint8, W * H).astype(np.float64)
    m = np.mean((x - y) ** 2)
    return 99.0 if m == 0 else round(10 * np.log10(255 ** 2 / m), 1)


def lire_son(f):
    return np.frombuffer(ff("-i", f, "-map", "0:a:0", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"), np.float32).reshape(-1, 2)


def trames(f):
    """Les trames d'un fichier ADTS, en-têtes compris."""
    b = open(f, "rb").read()
    out, i = [], 0
    while i < len(b):
        if b[i] != 0xFF or (b[i + 1] & 0xF6) != 0xF0:
            sys.exit("ADTS illisible à l'octet %d de %s" % (i, f))
        n = ((b[i + 3] & 0x03) << 11) | (b[i + 4] << 3) | (b[i + 5] >> 5)
        out.append(b[i:i + n]); i += n
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video"); p.add_argument("sortie")
    p.add_argument("--calque", required=True, help="signature rendue par rendre.py fin (MOV ProRes 4444)")
    p.add_argument("--depart", type=int, required=True, help="première image de l'ancienne signature")
    p.add_argument("--son", action="append", help="FICHIER:DECALAGE:VOLUME[:COUPE] ; sans cette option, les sons du rebond")
    p.add_argument("--sans-son", action="store_true", help="ne rien ajouter au son (il est alors recopié tel quel)")
    p.add_argument("--crf", type=int, default=15)
    a = p.parse_args()
    S = a.depart
    pk = paquets(a.video)
    n = len(pk)
    ordre = sorted(range(n), key=lambda i: pk[i][0])
    rang = {i: k for k, i in enumerate(ordre)}                          # rang d'affichage de chaque paquet
    pas = pk[ordre[1]][0] - pk[ordre[0]][0]
    cles = [i for i in range(n) if pk[i][2] and rang[i] == i and rang[i] <= S - 1]
    if not cles:
        sys.exit("pas d'image clé avant la signature")
    K = cles[-1]                                                        # GOP fermé : les K premiers paquets sont les K premières images
    if not (K < S < n):
        sys.exit("départ hors de la vidéo : %d (images %d, image clé %d)" % (S, n, K))
    tmp = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(a.sortie)))
    chemin = lambda nom: os.path.join(tmp, nom)

    # --- 1 et 2. la fin, image par image ---
    src = images(a.video, K, n - K)
    gel = R.vers_rgb(src[S - 1 - K])
    flou = cv2.resize(cv2.GaussianBlur(cv2.resize(gel, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6.0), (W, H),
                      interpolation=cv2.INTER_CUBIC)
    calque, neuves = R.Calque(os.path.abspath(a.calque)), []
    for k in range(K, n):
        if k < S:
            neuves.append(src[k - K]); continue
        beta = R.lisse(((k - S) / FPS - 0.45) / 0.40)
        f = gel * (1 - beta) + flou * beta if beta > 0 else gel
        c, _ = calque.suivante()
        al = c[..., 3:4].astype(np.float32) / 255.0
        neuves.append(R.vers_yuv(f * (1 - al) + c[..., :3].astype(np.float32) * al))

    # --- 3. encodage de la fin, mêmes paramètres que la vidéo, puis raccord ---
    fin, debut, liste = chemin("fin.mp4"), chemin("debut.mp4"), chemin("liste.txt")
    ff("-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
       "-c:v", "libx264", "-preset", "medium", "-crf", str(a.crf), "-pix_fmt", "yuv420p",
       "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
       "-bsf:v", "filter_units=remove_types=6", *MUX[:6], fin, input=b"".join(neuves))
    if entetes(fin) != entetes(a.video):
        sys.exit("en-têtes SPS/PPS différents de ceux de la vidéo : la fin ne se raccorde pas, passer par remplacer.py")
    ff("-i", a.video, "-map", "0:v:0", "-c", "copy", "-frames:v", str(K), *MUX[:6], debut)
    open(liste, "w", encoding="utf-8").write("file '%s'\nfile '%s'\n" % (debut, fin))

    # --- 4. le son : les bruitages, puis seulement les trames qui les couvrent ---
    D = lire_son(a.video).astype(np.float64)
    P, s0, s1, poses = D.copy(), None, None, []
    if not a.sans_son:
        dossier = R.dossier_sons()
        for texte in (a.son or SONS_REBOND):
            c = texte.split(":")
            s = R.son(os.path.join(dossier, c[0])).astype(np.float64) * float(c[2])
            if len(c) > 3:                                              # ne garder que le début du fichier, fondu de 60 ms
                s = s[:int(round(float(c[3]) * SR))].copy()
                k = min(len(s), int(0.06 * SR)); s[len(s) - k:] *= np.linspace(1.0, 0.0, k)[:, None]
            i0 = int(round((S / FPS + float(c[1])) * SR)); i1 = min(len(P), i0 + len(s))
            if i1 <= i0:
                continue
            s = s[:i1 - i0]
            crete = float(np.abs(P[i0:i1] + s).max())
            if crete > 0.89:                                            # le bruitage ne doit pas faire saturer le mixage d'origine
                g = max(0.0, (0.89 - float(np.abs(P[i0:i1]).max())) / max(1e-6, float(np.abs(s).max())))
                s = s * min(1.0, g)
            P[i0:i1] += s
            poses.append({"son": c[0], "debut_s": round(i0 / SR, 3), "crete_ajoutee": round(float(np.abs(s).max()), 3)})
            s0 = i0 if s0 is None else min(s0, i0); s1 = i1 if s1 is None else max(s1, i1)
    orig, neuf, mix = chemin("orig.aac"), chemin("neuf.aac"), chemin("mix.aac")
    ff("-i", a.video, "-map", "0:a:0", "-c", "copy", "-f", "adts", orig)
    T0 = trames(orig)
    k0 = k1 = None
    if s0 is not None:
        ff("-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", *AAC, "-f", "adts", neuf, input=np.clip(P, -1, 1).astype(np.float32).tobytes())
        T1 = trames(neuf)
        if len(T0) != len(T1):
            sys.exit("nombre de trames du son différent : %d et %d" % (len(T0), len(T1)))
        # la trame i (i >= 1) sort les échantillons [(i-1)N, iN) et couvre [(i-1)N, (i+1)N)
        k0, k1 = max(1, s0 // N - 2), min(len(T0) - 1, -(-s1 // N) + 2)
        open(mix, "wb").write(b"".join(T0[:k0] + T1[k0:k1 + 1] + T0[k1 + 1:]))
    else:
        open(mix, "wb").write(b"".join(T0))
    # -auto_convert 0 : sans lui, le raccord réécrit les en-têtes dans chaque image clé (41 octets de plus par image clé)
    ff("-f", "concat", "-safe", "0", "-auto_convert", "0", "-i", liste, "-itsoffset", "%.12f" % (-N / SR), "-i", mix, "-map", "0:v:0", "-map", "1:a:0",
       "-c", "copy", *MUX, a.sortie)

    # --- 5. contrôles ---
    v0, v1 = empreintes(a.video, "v"), empreintes(a.sortie, "v")
    a0, a1 = empreintes(a.video, "a"), empreintes(a.sortie, "a")
    pk2 = paquets(a.sortie)
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", a.sortie, "-f", "null", "-"], capture_output=True, text=True)
    lues = images(a.sortie, K, n - K)
    fidelite = [psnr(lues[i], neuves[i]) for i in range(n - K)]
    Sn = lire_son(a.sortie).astype(np.float64)
    r = {"images": n, "image_cle": K, "depart": S, "images_refaites": n - K, "sons": poses,
         "paquets_image_identiques_avant_la_fin": v0[:K] == v1[:K] and len(v1) == n,
         # avant la fin, mêmes horodatages paquet par paquet ; ensuite l'ordre des images B peut changer, pas les instants
         "horodatages_identiques": ([(x[0], x[1]) for x in pk[:K]] == [(x[0], x[1]) for x in pk2[:K]]
                                    and [x[1] for x in pk] == [x[1] for x in pk2]
                                    and sorted(x[0] for x in pk) == sorted(x[0] for x in pk2)),
         "images_cles_identiques": [x[2] for x in pk[:K + 1]] == [x[2] for x in pk2[:K + 1]],
         "decodage_sans_erreur": dec.returncode == 0 and not dec.stderr.strip(),
         "fidelite_de_la_fin_db": [min(fidelite), round(float(np.mean(fidelite)), 1)],
         "meme_duree_du_son": len(Sn) == len(D)}
    ok = all(r[c] for c in ("paquets_image_identiques_avant_la_fin", "horodatages_identiques", "images_cles_identiques",
                            "decodage_sans_erreur", "meme_duree_du_son")) and min(fidelite) >= 40
    if k0 is None:
        r["son_identique"] = a0 == a1
        ok = ok and r["son_identique"]
    else:
        z0, z1 = (k0 - 1) * N, (k1 + 1) * N                             # sortie des trames refaites et de leurs voisines
        dehors = np.ones(len(D), bool); dehors[z0:z1] = False
        autres = [i for i in range(len(a0)) if not (k0 <= i <= k1) and a0[i] != a1[i]] if len(a0) == len(a1) else ["nombre"]
        db = lambda err, ref: round(10 * np.log10(np.mean(err ** 2) / (np.mean(ref ** 2) + 1e-30) + 1e-30), 1)
        r.update(trames_du_son_refaites=[k0, k1], secondes_du_son_refaites=[round(z0 / SR, 3), round(z1 / SR, 3)],
                 trames_du_son_differentes_ailleurs=len(autres),
                 son_identique_ailleurs=bool(len(Sn) == len(D) and np.array_equal(Sn[dehors], D[dehors])),
                 ecart_jointure_debut_db=db(Sn[z0:z0 + 2 * N] - D[z0:z0 + 2 * N], D[z0:z0 + 2 * N]),
                 ecart_jointure_fin_db=db(Sn[z1 - 2 * N:z1] - D[z1 - 2 * N:z1], D[z1 - 2 * N:z1]),
                 crete_du_son=round(float(np.abs(Sn).max()), 3))
        ok = ok and not autres and r["son_identique_ailleurs"]
    for nom in os.listdir(tmp):
        os.remove(chemin(nom))
    os.rmdir(tmp)
    print(json.dumps(r, ensure_ascii=False))
    if not ok:
        sys.exit("contrôle en défaut")


if __name__ == "__main__":
    main()
