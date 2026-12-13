"""Rythme d'une musique avec librosa : tempo, temps, premiers temps des mesures, énergie de chaque mesure et montée la
plus nette (le drop), pour couper un montage sur la musique. Fabrique aussi une boucle rythmique libre de droits au
tempo voulu, pour un aperçu.
Usage :
  python3 rythme.py installer
  python3 rythme.py analyser MUSIQUE [SORTIE.json] [--debut S] [--duree S] [--mesure 4] [--premier-temps T]
                    [--planche rythme.png] [--clic apercu_clic.wav]
  python3 rythme.py boucle BPM SECONDES SORTIE.wav [--mesure 4] [--intro N]
MUSIQUE : tout fichier que lit ffmpeg (mp3, m4a, wav, ou la vidéo elle-même). Les temps sont en secondes du fichier.
Sortie : le tempo et une grille fixe (t = t0 + n x période) calculée sur tous les temps, les temps détectés, les
premiers temps des mesures (une estimation : --premier-temps l'impose), l'énergie de chaque mesure (0 à 1), le drop,
des coupes toutes les mesures et toutes les deux mesures, et les attaques les plus fortes.
librosa ne juge ni le goût ni l'humeur d'une musique : la personne écoute. --clic pose un clic sur chaque temps de la
grille (plus fort sur le premier de la mesure), mêlé à la musique, pour vérifier la grille à l'oreille.
boucle : grosse caisse, caisse claire sur les temps 2 et 4, charleston en croches, premier temps accentué ; --intro N
joue les N premières mesures au charleston seul, plus bas, pour un aperçu avec une montée."""
import json, math, os, subprocess, sys, wave
import numpy as np

LIBROSA = "1.0.1"   # version épinglée
SR = 22050
HOP = 512


def installer():
    try:
        import librosa
        print(f"librosa {librosa.__version__} déjà installé")
        return
    except ImportError:
        pass
    cmd = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", f"librosa=={LIBROSA}"]
    if subprocess.run(cmd + ["--break-system-packages"]).returncode and subprocess.run(cmd).returncode:
        sys.exit("librosa ne s'installe pas")
    import librosa
    print(f"librosa {librosa.__version__} installé")


def lire(chemin, debut=0.0, duree=None, sr=SR):
    cmd = ["ffmpeg", "-v", "error", "-nostdin"]
    if debut:
        cmd += ["-ss", f"{debut:.3f}"]
    cmd += ["-i", chemin]
    if duree:
        cmd += ["-t", f"{duree:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        sys.exit(f"ffmpeg ne lit pas {chemin} : {r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def ecrire_wav(chemin, y, sr, canaux=1):
    y = np.clip(y, -1, 1)
    pcm = (y * 32767).astype(np.int16)
    if canaux == 2 and pcm.ndim == 1:
        pcm = np.repeat(pcm[:, None], 2, axis=1)
    with wave.open(chemin, "wb") as w:
        w.setnchannels(canaux)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def grille(t_temps):
    """droite des moindres carrés sur les temps (n -> t), deux passes sans les écarts de plus d'un quart de temps"""
    n = np.arange(len(t_temps))
    garde = np.ones(len(t_temps), bool)
    for _ in range(2):
        periode, t0 = np.polyfit(n[garde], t_temps[garde], 1)
        garde = np.abs(t_temps - (t0 + periode * n)) < periode / 4
        if garde.sum() < 8:
            break
    return float(periode), float(t0)


def analyser(chemin, sortie=None, debut=0.0, duree=None, mesure=4, premier=None, planche=None, clic=None):
    import librosa
    y = lire(chemin, debut, duree)
    if len(y) < 4 * SR:
        sys.exit("moins de quatre secondes de son : pas de tempo fiable")
    d = len(y) / SR
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, aggregate=np.median)
    tempo_lib, fr = librosa.beat.beat_track(onset_envelope=env, sr=SR, hop_length=HOP, trim=False)
    tempo_lib = float(np.atleast_1d(tempo_lib)[0])
    t_temps = librosa.frames_to_time(fr, sr=SR, hop_length=HOP)
    if len(t_temps) < 8:
        sys.exit(f"seulement {len(t_temps)} temps trouvés : musique trop courte ou sans pulsation nette")
    periode, t0 = grille(t_temps)
    bpm = 60.0 / periode
    # le suivi des temps de librosa tombe un peu après l'attaque (enveloppe d'attaque, trames de 23 ms) : la grille se
    # recale sur le début des attaques qui l'entourent (retour au creux qui précède chaque attaque)
    att = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP, backtrack=True, units="time")
    if len(att):
        ecarts = att - (t0 + periode * np.round((att - t0) / periode))
        proches = ecarts[np.abs(ecarts) < min(0.06, periode / 6)]
        if len(proches) >= 8:
            t0 += float(np.median(proches))
    t0 = t0 - math.floor(t0 / periode) * periode            # premier temps de la grille à partir de 0
    n_grille = int((d - t0) / periode) + 1
    g = t0 + periode * np.arange(n_grille)
    # premier temps des mesures : la phase dont les temps portent le plus de basses (grosse caisse, basse) et où la
    # musique change (une partie commence presque toujours sur le premier temps)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
    f = librosa.fft_frequencies(sr=SR, n_fft=2048)
    rms = librosa.feature.rms(S=S, frame_length=2048, hop_length=HOP)[0]
    bas = S[f < 150].sum(axis=0)
    bas = bas / (bas.max() or 1)
    idx = np.clip(librosa.time_to_frames(g, sr=SR, hop_length=HOP), 0, len(bas) - 1)
    coup = np.array([bas[i:i + 4].max() for i in idx])           # la basse qui suit chaque temps (quatre trames)
    r = rms / (rms.max() or 1)
    pas = max(1, int(round(periode * SR / HOP)))
    saut = np.array([max(0.0, r[i:i + 2 * pas].mean() - r[max(0, i - 2 * pas):i].mean()) if i else 0.0 for i in idx])
    if premier is not None:
        phase = int(np.argmin(np.abs(g - (premier - debut)))) % mesure
        phase_source = "imposée (--premier-temps)"
    else:
        scores = [float(coup[k::mesure].mean() + 2 * saut[k::mesure].mean()) for k in range(mesure)]
        phase = int(np.argmax(scores))
        ecart = sorted(scores)[-1] - sorted(scores)[-2]
        phase_source = "estimée" + (" (peu nette : à vérifier à l'oreille, ou --premier-temps)" if ecart < 0.08 * max(scores) else "")
    mesures = g[phase::mesure]
    # énergie de chaque mesure, et la montée la plus nette
    bornes = list(mesures) + [d]
    if len(bornes) > 2 and bornes[-1] - bornes[-2] < 0.9 * periode * mesure:
        bornes.pop()                                         # une dernière mesure incomplète fausserait l'énergie
    e = []
    for a, b in zip(bornes[:-1], bornes[1:]):
        i0, i1 = librosa.time_to_frames([a, b], sr=SR, hop_length=HOP)
        e.append(float(rms[i0:max(i1, i0 + 1)].mean()))
    e = np.array(e) / (max(e) or 1)
    drop = None
    if len(e) >= 4:
        sauts = [e[i] - e[max(0, i - 2):i].mean() for i in range(2, len(e))]
        i = int(np.argmax(sauts)) + 2
        if sauts[i - 2] >= 0.15 and e[i] >= 0.6:
            drop = {"t": round(debut + float(mesures[i]), 3), "mesure": i + 1, "saut": round(float(sauts[i - 2]), 2)}
    pics = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP, units="frames")
    forts = sorted(sorted(pics, key=lambda k: -env[k])[:12])
    res = {
        "fichier": os.path.basename(chemin), "debut": debut, "duree": round(d, 3), "mesure": mesure,
        "tempo_bpm": round(bpm, 2), "tempo_librosa": round(tempo_lib, 2),
        "grille": {"t0": round(debut + t0, 4), "periode": round(periode, 5),
                   "ecart_median_ms": round(float(np.median(np.abs(t_temps - (t0 + periode * np.round((t_temps - t0) / periode))))) * 1000, 1)},
        "temps": [round(debut + float(t), 3) for t in t_temps],
        "premiers_temps": [round(debut + float(t), 3) for t in mesures], "premiers_temps_source": phase_source,
        "energie_par_mesure": [round(float(v), 2) for v in e],
        "drop": drop,
        "coupes": {"chaque_mesure": [round(debut + float(t), 3) for t in mesures],
                   "toutes_les_deux_mesures": [round(debut + float(t), 3) for t in mesures[::2]]},
        "attaques_fortes": [round(debut + float(librosa.frames_to_time(k, sr=SR, hop_length=HOP)), 3) for k in forts],
    }
    if sortie:
        json.dump(res, open(sortie, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"tempo {res['tempo_bpm']} BPM (librosa {res['tempo_librosa']}), un temps toutes les {periode:.3f} s, "
          f"une mesure de {mesure} temps toutes les {periode * mesure:.3f} s")
    print(f"grille fixe : t = {res['grille']['t0']:.3f} + n x {periode:.4f} s (écart médian des temps détectés : "
          f"{res['grille']['ecart_median_ms']} ms)")
    print(f"premier temps de mesure à {res['premiers_temps'][0]:.3f} s, {phase_source}")
    print(f"drop : {'à ' + str(drop['t']) + ' s (mesure ' + str(drop['mesure']) + ')' if drop else 'pas de montée nette'}")
    if sortie:
        print(f"-> {sortie}")
    if planche:
        dessiner(planche, rms, d, g, mesures, drop, debut, res)
    if clic:
        poser_clics(chemin, clic, debut, d, g, phase, mesure)
    return res


def dessiner(chemin, rms, d, g, mesures, drop, debut, res):
    from PIL import Image, ImageDraw
    W, H, M = 1800, 380, 40
    im = Image.new("RGB", (W, H), (18, 20, 26))
    dr = ImageDraw.Draw(im)
    x = lambda t: M + (W - 2 * M) * t / d
    v = rms / (rms.max() or 1)
    pas = max(1, len(v) // (W - 2 * M))
    for k in range(0, len(v), pas):
        t = k * HOP / SR
        h = v[k:k + pas].max() * (H - 120) / 2
        dr.line([(x(t), H / 2 + 10 - h), (x(t), H / 2 + 10 + h)], fill=(90, 100, 120))
    for t in g:
        dr.line([(x(t), 70), (x(t), H - 50)], fill=(70, 74, 84))
    for n, t in enumerate(mesures):
        dr.line([(x(t), 60), (x(t), H - 40)], fill=(235, 235, 235), width=2)
        if n % 4 == 0:
            dr.text((x(t) + 3, H - 36), f"{debut + t:.1f}", fill=(200, 200, 200))
    if drop:
        dr.line([(x(drop["t"] - debut), 40), (x(drop["t"] - debut), H - 30)], fill=(240, 180, 40), width=4)
        dr.text((x(drop["t"] - debut) + 6, 42), f"drop {drop['t']:.2f} s", fill=(240, 180, 40))
    dr.text((M, 12), f"{res['fichier']} : {res['tempo_bpm']} BPM, mesures en blanc, temps en gris, drop en jaune", fill=(255, 255, 255))
    im.save(chemin)
    print(f"-> {chemin}")


def bip(sr, freq, duree=0.045, gain=0.6):
    t = np.arange(int(sr * duree)) / sr
    return gain * np.sin(2 * np.pi * freq * t) * np.exp(-t / 0.012)


def poser_clics(chemin, sortie, debut, d, g, phase, mesure, sr=44100):
    y = lire(chemin, debut, d, sr) * 0.7
    for n, t in enumerate(g):
        b = bip(sr, 2400 if (n - phase) % mesure == 0 else 1500, gain=0.55 if (n - phase) % mesure == 0 else 0.35)
        i = int(t * sr)
        if i + len(b) < len(y):
            y[i:i + len(b)] += b
    ecrire_wav(sortie, y / max(1.0, float(np.abs(y).max()) / 0.95), sr, 2)
    print(f"-> {sortie} (musique et clics de la grille, à écouter)")


def boucle(bpm, secondes, sortie, mesure=4, intro=0, sr=44100):
    rng = np.random.default_rng(124)   # même boucle à chaque fois
    periode = 60.0 / bpm
    y = np.zeros(int(sr * (secondes + 1)))

    def poser(son, t):
        i = int(t * sr)
        j = min(len(y), i + len(son))
        if i < len(y):
            y[i:j] += son[:j - i]

    tk = np.arange(int(sr * 0.32)) / sr
    kick = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-tk / 0.04)) / sr) * np.exp(-tk / 0.11)
    ts = np.arange(int(sr * 0.2)) / sr
    bruit = rng.standard_normal(len(ts))
    caisse = (0.55 * bruit + 0.45 * np.sin(2 * np.pi * 185 * ts)) * np.exp(-ts / 0.07)
    th = np.arange(int(sr * 0.06)) / sr
    hat = np.diff(rng.standard_normal(len(th) + 1)) * np.exp(-th / 0.012) * 0.35
    n = 0
    while n * periode < secondes:
        t = n * periode
        en_intro = n < intro * mesure
        if not en_intro:
            poser(kick * (1.0 if n % mesure == 0 else 0.7), t)
            if n % mesure in (1, 3):
                poser(caisse * 0.6, t)
        for c in (0, 0.5):
            poser(hat * (0.45 if en_intro else 1.0), t + c * periode)
        n += 1
    y = y[:int(sr * secondes)]
    ecrire_wav(sortie, y / (np.abs(y).max() or 1) * 0.89, sr, 2)
    print(f"-> {sortie} : {bpm} BPM, {secondes} s, mesures de {mesure} temps" + (f", {intro} mesure(s) d'intro" if intro else ""))


def main():
    a = sys.argv[1:]

    def opt(nom, conv=float, defaut=None):
        return conv(a[a.index(nom) + 1]) if nom in a and a.index(nom) + 1 < len(a) else defaut
    if a[:1] == ["installer"]:
        return installer()
    if a[:1] == ["boucle"] and len(a) >= 4:
        return boucle(float(a[1]), float(a[2]), a[3], mesure=opt("--mesure", int, 4), intro=opt("--intro", int, 0))
    if a[:1] == ["analyser"] and len(a) >= 2:
        try:
            import librosa  # noqa: F401
        except ImportError:
            installer()
        sortie = a[2] if len(a) > 2 and not a[2].startswith("--") else None
        return analyser(a[1], sortie, debut=opt("--debut", float, 0.0), duree=opt("--duree"), mesure=opt("--mesure", int, 4),
                        premier=opt("--premier-temps"), planche=opt("--planche", str), clic=opt("--clic", str))
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
