"""Retirer d'un épisode fini les extraits de titres du commerce, à l'aide de la piste musique.wav du Master.

Pour la version YouTube d'un épisode dont la trend tient à un titre du commerce. build_serie.py écrit à part la
musique posée (<name>/musique.wav, à garder avec le master de l'épisode) : le son du rendu fini vaut voix + bruitages
+ cette piste, passée par le limiteur. On retranche la piste, alignée à l'échantillon près (le codage AAC décale le
son de quelques millisecondes : 239 échantillons sur un épisode de décembre 2026) et à son gain dans chaque extrait ;
ce qui reste de la musique (bruit du codage, action du limiteur, une trentaine de dB plus bas) est coupé par une
porte, seulement là où la musique jouait : la voix et les bruitages passent.
Mode d'emploi : serie/LISEZ-MOI.md, « La version YouTube ».

Usage : python3 retirer_titres.py FINAL.mp4 MUSIQUE.wav SORTIE.mkv [--porte -36]
SORTIE.mkv garde l'image de FINAL.mp4 telle quelle et un son sans perte : on la donne ensuite à version_youtube.py.
Le rapport donne, entre autres, « trace_de_la_piste_db » : ce qui reste de la piste dans le son nettoyé
(-48 dB sur l'épisode de décembre 2026, à comparer au 0 dB de départ).
Besoin : ffmpeg et numpy.
"""
import argparse, json, subprocess
import numpy as np

SR = 48000


def lire_son(chemin):
    brut = subprocess.run(["ffmpeg", "-v", "error", "-i", chemin, "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                          capture_output=True, check=True).stdout
    return np.frombuffer(brut, np.float32).reshape(-1, 2).astype(np.float64)


def db(x):
    return round(float(20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)), 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("final"); p.add_argument("musique"); p.add_argument("sortie")
    p.add_argument("--porte", type=float, default=-36.0, help="seuil de la porte dans les extraits (dBFS, 10 ms)")
    a = p.parse_args()

    fin = lire_son(a.final)
    mus = lire_son(a.musique)
    n = len(fin)

    # extraits : là où la piste de musique n'est pas muette (trous de moins de 0,1 s comblés)
    idx = np.flatnonzero(np.abs(mus).max(axis=1) > 1e-4)
    if not len(idx):
        raise SystemExit("piste de musique muette : rien à retirer")
    extraits = []
    debut = prec = idx[0]
    for i in idx[1:]:
        if i - prec > SR // 10:
            extraits.append((debut, prec)); debut = i
        prec = i
    extraits.append((debut, prec))

    # décalage entre la piste et le rendu : corrélation sur les extraits, à ±0,1 s
    F = fin.mean(axis=1); M = mus.mean(axis=1)

    def corr(dec):
        num = den_f = den_m = 0.0
        for d0, d1 in extraits:
            i0, i1 = d0 + dec, min(d1 + dec, n)
            if i0 < 0 or i1 <= i0:
                continue
            f, m = F[i0:i1], M[d0:d0 + (i1 - i0)]
            num += np.dot(f, m); den_f += np.dot(f, f); den_m += np.dot(m, m)
        return num / np.sqrt(den_f * den_m + 1e-18)
    grossier = max(range(-4800, 4801, 16), key=corr)
    dec = max(range(grossier - 16, grossier + 17), key=corr)

    piste = np.zeros_like(fin)
    a0, b0 = max(0, dec), min(n, len(mus) + dec)
    piste[a0:b0] = mus[a0 - dec:b0 - dec]

    propre = fin.copy()
    rapport = {"decalage_echantillons": int(dec), "correlation": round(float(corr(dec)), 4), "extraits": []}
    h = SR // 100
    for d0, d1 in extraits:
        i0, i1 = max(0, d0 + dec - SR // 20), min(n, d1 + dec + SR // 20)
        f, m = fin[i0:i1], piste[i0:i1]
        g = float(np.sum(f * m) / np.sum(m * m))
        r = f - g * m
        # porte : sous le seuil, ce qui reste n'est que la trace de la musique
        nb = len(r) // h + 1
        rr = np.pad(r.mean(axis=1), (0, nb * h - len(r)))
        niveau = 20 * np.log10(np.sqrt(np.mean(rr.reshape(nb, h) ** 2, axis=1)) + 1e-12)
        ouvert = (niveau > a.porte).astype(float)
        ouvert = np.maximum(ouvert, (np.convolve(ouvert, np.ones(9), "same") > 0).astype(float))   # tenue de 40 ms
        ouvert = np.convolve(ouvert, np.ones(5) / 5, "same")                                      # pas de clic
        porte = np.clip(np.repeat(ouvert, h)[:len(r)], 0, 1)
        joue = np.abs(m).max(axis=1) > 1e-4
        porte = np.where(joue, porte, 1.0)                   # hors de la musique, la porte reste ouverte
        propre[i0:i1] = r * porte[:, None]
        rapport["extraits"].append({"de": round(i0 / SR, 3), "a": round(i1 / SR, 3), "gain": round(g, 4),
                                    "musique_db": db(g * m[joue]), "reste_avant_porte_db": db(r[joue]),
                                    "reste_apres_porte_db": db(propre[i0:i1][joue]),
                                    "porte_ouverte_part": round(float(np.mean(porte[joue])), 3)})
    sel = np.abs(piste).max(axis=1) > 1e-4
    proj = np.sum(propre[sel] * piste[sel]) / np.sum(piste[sel] ** 2)
    rapport["trace_de_la_piste_db"] = round(float(20 * np.log10(abs(proj) + 1e-12)), 1)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.final, "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "pcm_f32le", "-map_metadata", "-1", a.sortie],
                   input=np.ascontiguousarray(propre, np.float32).tobytes(), check=True)
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
