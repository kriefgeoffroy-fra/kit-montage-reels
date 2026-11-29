"""Fin musicale posée après la chute d'un épisode déjà monté : un extrait court d'un morceau connu, seul.

Part du fichier final validé. Le début (jusqu'à la pastille de la chute, figée) et la fin de la signature sont recopiés
sans réencodage ; seul le passage du milieu est refait :
- l'image figée sur le rire continue de se resserrer sur le visage, passe en noir et blanc, la pastille
  de la chute garde sa couleur, le noir gagne les bords ;
- le titre connu joue seul pendant ce plan, plus fort que le son accroché à la publication ;
- puis le plan large et la signature en vagues, inchangés.

Usage : python3 build_fin.py SOURCE.mp4 MUSIQUE DEBUT COUPE SORTIE.mp4 [--lufs -13] [--images-seules]
  DEBUT : instant de MUSIQUE où l'extrait commence (il tombe sur la coupe vers le noir et blanc)
  COUPE : instant de MUSIQUE où l'on passe au plan large de la signature (la musique s'éteint en 0,45 s après)
"""
import argparse, json, os, subprocess, sys
import numpy as np
import cv2

FPS = 30
W, H = 1080, 1920
F_BASE = 5099          # dernière image figée avec la pastille pleine (169,967 s)
F_CUT = 5100           # première image retirée (170,0 s) : la pastille s'efface, image de transition
F_RESUME = 5103        # début du plan large sous la signature (170,1 s)
F_END = 5235           # nombre d'images de la source (174,5 s)
# Les coupes tombent sur des images clés de la source : avant elles, recopie ; entre elles, réencodage.
MODES = {
    # fichier maître (fichier final, CRF 19) : images clés à 167,433 s (5023) et 170,1 s (5103)
    "maitre": dict(tete=5023, queue=5103,
                   x264=["-c:v", "libx264", "-preset", "fast", "-crf", "19", "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", "30"]),
    # copie pour les réseaux (GOP fermés de 2 s) : images clés à 170,0 s (5100) et 172,0 s (5160)
    "meta": dict(tete=5100, queue=5160, passes=True,
                 x264=["-c:v", "libx264", "-preset", "slow", "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
                       "-r", "30", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-flags:v", "+cgop",
                       "-x264-params", "stitchable=1"]),
}
COULEURS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
ANCRE = (790.0, 868.0)  # visage (mesuré à 812, 868), un peu à gauche pour garder la pastille lisible
V0 = 0.0005 * FPS      # vitesse du resserrement à la fin de l'image figée d'origine (par seconde)
Z_FIN = 1.12           # resserrement total : au-delà, la pastille sort du cadre à gauche
FONDU_MUSIQUE = 0.45   # extinction du titre sur le plan large
VERS_RGB = "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24"
VERS_YUV = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def images(src, t0, skip, n):
    """n images RGB décodées (matrice bt709) à partir de l'image clé t0, après en avoir sauté `skip`"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", src, "-map", "0:v", "-vf", VERS_RGB,
                          "-frames:v", str(skip + n), "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    assert len(a) == skip + n, (len(a), skip + n)
    return a[skip:]


def masque_pastille(rgb):
    """pastille de la chute (couleur 1 de la série, 4ECDC4) et ses lettres : elle garde sa couleur"""
    d = np.abs(rgb.astype(np.int16) - np.array([78, 205, 196], np.int16)).sum(2)
    m = (d < 70).astype(np.uint8)
    m[:1000] = 0; m[1600:] = 0                                   # la pastille est en bas, rien d'autre
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    plein = m.copy(); ff = np.zeros((H + 2, W + 2), np.uint8)
    cv2.floodFill(plein, ff, (0, 0), 1)                          # tout ce qui est relié au bord
    trous = (plein == 0).astype(np.uint8)                        # l'intérieur des lettres
    m = np.maximum(m, trous)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); m = (lab == k).astype(np.uint8)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    return cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.2)


def lisse(p):
    p = min(1.0, max(0.0, p)); return p * p * (3 - 2 * p)


def plan_noir_et_blanc(base, n):
    """le resserrement continue, la couleur s'en va, le noir gagne les bords"""
    img = base.astype(np.float32) / 255.0
    msk = masque_pastille(base)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - ANCRE[0]) / (0.62 * W)) ** 2 + ((yy - ANCRE[1]) / (0.62 * H)) ** 2)
    vign = np.clip(r - 0.35, 0, None) ** 1.6                    # 0 au centre, monte vers les bords
    D = n / FPS
    out = []
    for k in range(n):
        t = k / FPS; p = t / D
        z = 1.0 + V0 * t + (Z_FIN - 1.0 - V0 * D) * lisse(p)
        M = np.float32([[z, 0, ANCRE[0] * (1 - z)], [0, z, ANCRE[1] * (1 - z)]])
        im = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
        mk = cv2.warpAffine(msk, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[..., None]
        s = lisse((t - 0.10) / 0.70)                             # la couleur part en 0,7 s
        g = im[..., 0] * 0.2126 + im[..., 1] * 0.7152 + im[..., 2] * 0.0722
        g = np.clip((g - 0.04) / 0.92, 0, 1)
        g = g + 0.35 * (g - g * g) * (g - 0.5) * 4 * 0.5         # petite courbe en S
        g = np.clip(g * (1 - 0.10 * s), 0, 1)[..., None]
        fond = im * (1 - s) + g * s
        v = 1 - np.clip(vign * (0.95 * lisse((t - 0.25) / 1.6)), 0, 0.62)[..., None]
        fond = fond * v
        pas = im * (1 - 0.35 * (1 - v))                          # la pastille garde sa couleur, à peine assombrie
        res = fond * (1 - mk) + pas * mk
        out.append(np.clip(res * 255 + 0.5, 0, 255).astype(np.uint8))
    return out


def lire_audio(path, sr=48000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "2", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def sonie(x, sr=48000):
    """sonie intégrée (LUFS) d'un extrait, par ffmpeg ebur128"""
    tmp = "/tmp/_sonie.wav"
    import wave
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    i = [l for l in r.splitlines() if l.strip().startswith("I:")]
    return float(i[-1].split()[1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source"); ap.add_argument("musique"); ap.add_argument("debut", type=float); ap.add_argument("coupe", type=float)
    ap.add_argument("sortie"); ap.add_argument("--lufs", type=float, default=-13.0)
    ap.add_argument("--images-seules", action="store_true", help="ne fait que les images du plan (contrôle)")
    ap.add_argument("--mode", choices=sorted(MODES), default="maitre")
    a = ap.parse_args()
    wd = os.path.join(os.path.dirname(os.path.abspath(a.sortie)), "fin_tmp"); os.makedirs(wd, exist_ok=True)
    D = a.coupe - a.debut
    n = int(round(D * FPS)); D = n / FPS
    nouv = (F_END - (F_RESUME - F_CUT) + n) / FPS
    print(f"plan noir et blanc : {n} images ({D:.2f} s) ; durée finale {nouv:.2f} s")
    assert nouv <= 180.0, "au-delà de 3 minutes, Instagram ne propose plus le reel"

    MD = MODES[a.mode]
    if F_CUT > MD["tete"]:
        avant_coupe = images(a.source, MD["tete"] / FPS, 0, F_CUT - MD["tete"])   # de l'image clé jusqu'à la pastille figée
        base = avant_coupe[F_BASE - MD["tete"]]
    else:
        avant_coupe = []
        base = images(a.source, 168.0, F_BASE - 5040, 1)[0]
    nb = plan_noir_et_blanc(base, n)
    np.save(os.path.join(wd, "nb_premiere.npy"), nb[0][::4, ::4]); np.save(os.path.join(wd, "nb_derniere.npy"), nb[-1][::4, ::4])
    for k in (0, n // 3, 2 * n // 3, n - 1):
        cv2.imwrite(os.path.join(wd, f"nb_{k:03d}.jpg"), cv2.cvtColor(nb[k], cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    if a.images_seules:
        return

    # ---- milieu : de l'image clé à la pastille figée, le plan noir et blanc, puis le plan large jusqu'à l'image clé suivante
    suite = images(a.source, F_CUT / FPS, F_RESUME - F_CUT, MD["queue"] - F_RESUME) if MD["queue"] > F_RESUME else []
    mid_src = os.path.join(wd, "milieu.mkv")
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-c:v", "ffv1", mid_src], stdin=subprocess.PIPE)
    for fr in list(avant_coupe) + nb + list(suite): enc.stdin.write(fr.tobytes())
    enc.stdin.close(); enc.wait()
    n_mid = len(avant_coupe) + len(nb) + len(suite)
    mid = os.path.join(wd, "milieu.mp4"); log = os.path.join(wd, "passes")
    if MD.get("passes"):
        debit = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=bit_rate", "-of", "csv=p=0",
                                    a.source], capture_output=True, text=True).stdout.strip())
        for p in (1, 2):
            run(["ffmpeg", "-y", "-v", "error", "-i", mid_src, "-vf", VERS_YUV] + MD["x264"] + COULEURS
                + ["-b:v", str(int(debit * 0.85)), "-passlogfile", log, "-pass", str(p), "-an"] + (["-f", "null", "/dev/null"] if p == 1 else [mid]))
    else:
        run(["ffmpeg", "-y", "-v", "error", "-i", mid_src, "-vf", VERS_YUV] + MD["x264"] + COULEURS + ["-an", mid])

    # ---- début et fin recopiés : coupes franches sur les images clés de la source
    tete, queue = os.path.join(wd, "tete.mp4"), os.path.join(wd, "queue.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", a.source, "-map", "0:v", "-c", "copy", "-frames:v", str(MD["tete"]), tete])
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{MD['queue'] / FPS:.3f}", "-i", a.source, "-map", "0:v", "-c", "copy", queue])
    def compte(f):
        return int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries", "stream=nb_read_packets",
                                   "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip())
    nt, nm, nq = compte(tete), compte(mid), compte(queue)
    print(f"images : début {nt} (attendu {MD['tete']}), milieu {nm} (attendu {n_mid}), fin {nq} (attendu {F_END - MD['queue']})")
    assert (nt, nm, nq) == (MD["tete"], n_mid, F_END - MD["queue"]), "découpe sur les images clés à revoir"
    from nals import params
    assert params(tete) == params(mid) == params(queue), "en-têtes différents : recollage impossible sans réencodage"
    liste = os.path.join(wd, "liste.txt")
    open(liste, "w").write("".join(f"file '{p}'\n" for p in (tete, mid, queue)))
    video = os.path.join(wd, "video.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", liste, "-c", "copy", video])

    # ---- son : la version validée, le titre connu seul pendant le plan noir et blanc, puis la signature
    sr = 48000
    orig = lire_audio(a.source)
    mus = lire_audio(a.musique)
    i0, i1 = int(round(a.debut * sr)), int(round((a.coupe + FONDU_MUSIQUE) * sr))
    ext = mus[i0:i1].copy()
    gain = 10 ** ((a.lufs - sonie(mus[i0:int(round(a.coupe * sr))])) / 20)
    ext *= gain
    fi = int(0.012 * sr); ext[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(FONDU_MUSIQUE * sr); ext[-fo:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo)))[:, None]
    c0, c1 = int(round(F_CUT / FPS * sr)), int(round(F_RESUME / FPS * sr))
    avant = orig[:c0].copy(); f8 = int(0.008 * sr); avant[-f8:] *= np.linspace(1, 0, f8)[:, None]
    apres = orig[c1:].copy(); f15 = int(0.15 * sr); apres[:f15] *= np.linspace(0, 1, f15)[:, None]
    trou = np.zeros((int(round(D * sr)), 2), np.float32)
    son = np.concatenate([avant, trou, apres])
    son[c0:c0 + len(ext)] += ext[:max(0, min(len(ext), len(son) - c0))]
    wav = os.path.join(wd, "son.wav")
    import wave
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(son, -1, 1) * 32767).astype(np.int16).tobytes())
    print(f"titre connu : gain {20 * np.log10(gain):+.1f} dB, visé {a.lufs} LUFS sur l'extrait")

    # ---- assemblage : image recopiée, son en AAC, ni métadonnées ni signature d'encodeur
    tmp = os.path.join(wd, "assemble.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-af", "alimiter=limit=0.84:attack=5:release=50:level=false:latency=1", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", "48000", "-flags:a", "+bitexact",
         "-shortest", "-map_metadata", "-1", "-movflags", "+faststart", tmp])
    run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-map", "0", "-c", "copy", "-bsf:v", "filter_units=remove_types=6",
         "-map_metadata", "-1", "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-fflags", "+bitexact",
         "-flags", "+bitexact", "-movflags", "+faststart", a.sortie])
    print("fini ->", a.sortie, os.path.getsize(a.sortie), "octets")


if __name__ == "__main__":
    main()
