"""Version YouTube d'un épisode : aucune musique protégée, une musique de fond libre de droits sous la voix.

YouTube bloque dans le monde entier un Short de plus d'une minute qui porte une revendication Content ID active,
quelle que soit la politique de l'ayant droit, même pour quelques secondes d'un titre connu. La version YouTube d'un
épisode ne garde donc aucun titre du commerce et prend une musique de fond libre de droits (faite par un modèle de
musique local, ou tirée d'une bibliothèque sans revendication) ; les autres réseaux gardent leur version.
Mode d'emploi : serie/LISEZ-MOI.md, « La version YouTube ».

On part d'un montage sans titre du commerce : une version déjà montée sans lui, ou le rendu fini passé par
retirer_titres.py.
L'image est copiée telle quelle. Le son du montage (voix, ambiance, bruitages) est gardé ; la musique passe dessous :
- mise au niveau du fond (--fond, en LUFS intégrés, mesurés par ffmpeg ebur128 sur le passage utilisé) ;
- baissée de --sous-voix dB quand quelqu'un parle (enveloppe du son du montage au-dessus de --seuil, attaque
  0,12 s, retour 0,6 s, trous de moins de 0,6 s comblés : elle ne pompe pas entre deux mots) ;
- montée de --montee dB pendant la signature en vagues (--fin : son début, 3,9 s avant la fin par défaut), qu'aucun
  bruitage ne fait baisser ;
- fondu d'entrée de 0,5 s, fondu de sortie sur les --fondu-sortie dernières secondes ;
- --fin-naturelle : le morceau est pris pour que sa vraie fin (dernier son au-dessus de -40 dBFS) tombe sur la
  dernière image. Bon pour un morceau qui finit sur un coup ; un morceau qui finit en long fondu se cale plutôt avec
  --debut-musique, pour qu'un passage plein joue sous la signature.
Le mélange est remis à -14 LUFS par un gain fixe, limité à -1,5 dB, encodé une seule fois en AAC 256 kb/s sans
substitution de bruit, puis remuxé sans métadonnées ni signature d'encodeur. La musique seule, à son niveau dans le
mélange, est écrite à côté (SORTIE.musique.wav), pour retoucher sans tout refaire.

Usage : python3 version_youtube.py VIDEO MUSIQUE SORTIE.mp4 [--debut-musique S | --fin-naturelle] [--fin S]
        [--fond -22] [--sous-voix -6] [--montee 6] [--seuil -26] [--fondu-sortie 1.5]
Besoin : ffmpeg et numpy.
"""
import argparse, json, os, re, subprocess, sys, tempfile
import numpy as np

SR = 48000
HOP = 0.02            # pas de l'enveloppe (s)


def lire_son(chemin, debut=0.0):
    filtre = f"atrim=start={debut},asetpts=PTS-STARTPTS"
    cmd = ["ffmpeg", "-v", "error", "-i", chemin, "-vn", "-af", filtre, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    brut = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(brut, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def mesure(x):
    """sonie intégrée (LUFS) et crête vraie (dBTP) d'un son stéréo, par ffmpeg ebur128"""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       input=np.ascontiguousarray(x, np.float32).tobytes(), capture_output=True).stderr.decode("utf-8", "replace")
    i = re.findall(r"I:\s+(-?[0-9.]+|-inf) LUFS", r)
    p = re.findall(r"Peak:\s+(-?[0-9.]+|-inf) dBFS", r)
    vers = lambda v: float("-inf") if v == "-inf" else float(v)
    return (vers(i[-1]) if i else None), (vers(p[-1]) if p else None)


def duree_video(chemin):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                          "-show_entries", "stream=nb_read_packets,r_frame_rate", "-of", "json", chemin],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return int(s["nb_read_packets"]) * den / num


def lissage(cible_db, attaque, retour):
    """suiveur à un pôle, en dB : descend en `attaque` s, remonte en `retour` s"""
    a_desc = np.exp(-HOP / attaque); a_mont = np.exp(-HOP / retour)
    out = np.empty_like(cible_db); v = cible_db[0]
    for i, c in enumerate(cible_db):
        a = a_desc if c < v else a_mont
        v = a * v + (1 - a) * c
        out[i] = v
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video"); p.add_argument("musique"); p.add_argument("sortie")
    p.add_argument("--debut-musique", type=float, default=0.0)
    p.add_argument("--fin-naturelle", action="store_true", help="caler la vraie fin du morceau sur la dernière image")
    p.add_argument("--fin", type=float, default=None, help="début de la signature de fin (s)")
    p.add_argument("--fond", type=float, default=-22.0, help="niveau de la musique seule, LUFS intégrés")
    p.add_argument("--sous-voix", type=float, default=-6.0, help="baisse sous la voix (dB)")
    p.add_argument("--montee", type=float, default=6.0, help="montée pendant la signature (dB)")
    p.add_argument("--seuil", type=float, default=-26.0, help="seuil de parole sur le son du montage (dBFS)")
    p.add_argument("--fondu-sortie", type=float, default=1.5)
    a = p.parse_args()

    total = duree_video(a.video)
    n = int(round(total * SR))
    voix = lire_son(a.video)
    voix = np.pad(voix, ((0, max(0, n - len(voix))), (0, 0)))[:n]
    debut = a.debut_musique
    if a.fin_naturelle:
        brut = lire_son(a.musique)
        fin_morceau = np.flatnonzero(np.abs(brut.mean(axis=1)) > 10 ** (-40 / 20))[-1] / SR
        debut = fin_morceau - total
        if debut < 0:
            sys.exit(f"morceau trop court pour une fin naturelle : {fin_morceau:.1f} s pour {total:.1f} s")
    musique = lire_son(a.musique, debut)
    if len(musique) < n:
        sys.exit(f"musique trop courte : {len(musique) / SR:.1f} s pour {total:.1f} s")
    musique = musique[:n]
    l_mus, _ = mesure(musique)
    musique *= 10 ** ((a.fond - l_mus) / 20)

    # parole : enveloppe du son du montage
    h = int(HOP * SR); nf = n // h + 1
    mono = np.pad(voix.mean(axis=1), (0, nf * h - n))
    env = 20 * np.log10(np.sqrt(np.mean(mono.reshape(nf, h) ** 2, axis=1)) + 1e-9)
    marque = np.zeros(nf, bool)
    k_av, k_ap = int(0.15 / HOP), int(0.35 / HOP)           # baisser un peu avant, remonter un peu après
    for i in np.flatnonzero(env > a.seuil):
        marque[max(0, i - k_av): i + k_ap + 1] = True
    i = 0
    while i < nf:                                             # trous de moins de 0,6 s comblés
        if marque[i]:
            i += 1; continue
        j = i
        while j < nf and not marque[j]:
            j += 1
        if i > 0 and j < nf and (j - i) * HOP < 0.6:
            marque[i:j] = True
        i = j
    fin = a.fin if a.fin is not None else total - 3.9
    t = np.arange(nf) * HOP
    sig = t >= fin
    marque[sig] = False
    cible = np.where(marque, a.sous_voix, 0.0) + np.where(sig, a.montee, 0.0)
    gain = np.interp(np.arange(n) / SR, t, 10 ** (lissage(cible, attaque=0.12, retour=0.6) / 20))
    fi = int(0.5 * SR); gain[:fi] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fi))
    fo = max(1, int(a.fondu_sortie * SR)); gain[-fo:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo))
    fond = musique * gain[:, None]
    mix = voix + fond

    l_mix, _ = mesure(mix)
    g = 10 ** ((-14.0 - l_mix) / 20)
    mix *= g; fond *= g
    _, crete = mesure(mix)

    def niveau(masque):
        zones = np.flatnonzero(masque)
        if len(zones) < int(3 / HOP):
            return None
        sel = np.concatenate([np.arange(z * h, min(n, (z + 1) * h)) for z in zones])
        l, _ = mesure(fond[sel])
        return None if l is None or l == float("-inf") else round(l, 1)
    rapport = {"duree": round(total, 3), "debut_musique": round(debut, 3), "musique_lufs_source": round(l_mus, 1),
               "musique_sous_la_voix_lufs": niveau(marque & ~sig), "musique_sans_voix_lufs": niveau(~marque & ~sig),
               "musique_signature_lufs": niveau(sig), "mix_avant_gain_lufs": round(l_mix, 2),
               "gain_final_db": round(20 * np.log10(g), 2), "crete_vraie_avant_limiteur_db": round(crete, 2)}

    with tempfile.TemporaryDirectory() as tmp:
        etape = os.path.join(tmp, "etape.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                        "-af", "alimiter=limit=0.841:level=false:attack=2:release=50",
                        "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", str(SR),
                        "-flags:a", "+bitexact", "-map_metadata", "-1", "-map_chapters", "-1", "-t", f"{total:.3f}", etape],
                       input=np.ascontiguousarray(mix, np.float32).tobytes(), check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", etape, "-map", "0", "-c", "copy",
                        "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1", "-map_chapters", "-1",
                        "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
                        "-movflags", "+faststart", a.sortie], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "pcm_f32le", "-fflags", "+bitexact", os.path.splitext(a.sortie)[0] + ".musique.wav"],
                   input=np.ascontiguousarray(fond, np.float32).tobytes(), check=True)
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
