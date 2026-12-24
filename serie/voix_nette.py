"""Voix d'un lieu bruyant : crêtes écrêtées réparées, bruit du lieu atténué (modèle DPDFNet 48 kHz, lancé par
sherpa-onnx), timbre rééquilibré vers la courbe moyenne de la parole. Écrit c<rush>/audio48k_net.wav, que assemble.py prend
pour les segments de parole quand l'EDL porte VOIX_NETTE = True ; les plans d'action et la nappe gardent le son d'origine.
Usage : python3 voix_nette.py RUSH[:limite[:eq]] ...        limite : plafond d'atténuation du bruit en dB (18 par défaut, 10 pour
                                                             un lieu calme) ; eq : part de l'écart de timbre corrigée (0,6)
        python3 voix_nette.py --voix RUSH t0 t1             dit si quelqu'un parle près du téléphone dans cette plage d'un rush
                                                             (à vérifier avant de laisser le son d'un plan de coupe sous l'interview)"""
import os, sys, json, wave, subprocess
import numpy as np
import scipy.signal as sg
from scipy.interpolate import CubicSpline

MODELE = os.path.expanduser("~/models/denoise/dpdfnet2_48khz_hr.onnx")
SECOND = os.path.expanduser("~/models/denoise/gtcrn_simple.onnx")            # GTCRN : 0,5 Mo, 16 kHz, ne sert qu'à réécouter un mot rendu
_dn = {}


def lire(p):
    with wave.open(p) as w:
        sr = w.getframerate(); ch = w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return sr, x.reshape(-1, ch)


def ecrire(p, x, sr=48000):
    x = np.asarray(x, np.float32)
    if x.ndim == 1: x = x[:, None]
    with wave.open(p, "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767.0).astype(np.int16).tobytes())


def modele(chemin, octets):
    """modèle pris une fois sur le dépôt de sherpa-onnx"""
    if not (os.path.exists(chemin) and os.path.getsize(chemin) > octets):
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        subprocess.run(["curl", "-sSL", "-A", "Mozilla/5.0", "-o", chemin,
                        "https://github.com/k2-fsa/sherpa-onnx/releases/download/speech-enhancement-models/" + os.path.basename(chemin)], check=True)
    return chemin


def debruiter(mono, sr=48000, limite_db=0.0):
    """limite_db = 0 : débruitage complet ; sinon l'atténuation du bruit est plafonnée à cette valeur."""
    import sherpa_onnx
    modele(MODELE, 1e6)
    if limite_db not in _dn:
        mc = sherpa_onnx.OfflineSpeechDenoiserModelConfig(
            dpdfnet=sherpa_onnx.OfflineSpeechDenoiserDpdfNetModelConfig(model=MODELE, attenuation_limit_db=limite_db))
        mc.num_threads = 2
        _dn[limite_db] = sherpa_onnx.OfflineSpeechDenoiser(sherpa_onnx.OfflineSpeechDenoiserConfig(model=mc))
    out = _dn[limite_db](np.ascontiguousarray(mono, dtype=np.float32), sr)
    y = np.asarray(out.samples, dtype=np.float32)
    assert out.sample_rate == sr
    if len(y) < len(mono): y = np.concatenate([y, np.zeros(len(mono) - len(y), np.float32)])
    return y[:len(mono)]


def db(x):
    return float(20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-9))


TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())
# spectre moyen de la parole (Byrne et al., 1994), niveaux par tiers d'octave
REF = {100: 54.4, 125: 57.7, 160: 56.8, 200: 60.2, 250: 60.3, 315: 59.0, 400: 62.1, 500: 62.1, 630: 60.5, 800: 56.8, 1000: 53.7,
       1250: 53.0, 1600: 52.0, 2000: 48.7, 2500: 48.1, 3150: 46.8, 4000: 45.6, 5000: 44.5, 6300: 44.3, 8000: 43.7, 10000: 43.4}


def reparer_cretes(x, seuil=0.985):
    """Les passages collés au maximum sont redessinés par une courbe passant par les échantillons voisins."""
    x = x.astype(np.float64).copy(); c = np.abs(x) >= seuil * np.abs(x).max()
    idx = np.flatnonzero(np.diff(np.concatenate([[0], c.view(np.int8), [0]]))).reshape(-1, 2)
    n = 0
    for i0, i1 in idx:                                   # [i0, i1[
        if i1 - i0 < 2 or i0 < 6 or i1 > len(x) - 6: continue
        kx = np.r_[i0 - 4:i0, i1:i1 + 4]
        if c[kx].any(): continue
        v = CubicSpline(kx, x[kx])(np.arange(i0, i1)); s = np.sign(x[i0])
        x[i0:i1] = s * np.maximum(np.abs(v) * (np.sign(v) == s), np.abs(x[i0:i1])); n += 1
    return x, n


def ecart_timbre(voix, sr):
    """écart (dB) du spectre moyen de la voix à la référence, par tiers d'octave, calé sur 315-2000 Hz"""
    f = int(0.02 * sr); k = len(voix) // f
    fr = 20 * np.log10(np.sqrt((voix[:k * f].reshape(k, f) ** 2).mean(1)) + 1e-9)
    X = np.concatenate([voix[i * f:(i + 1) * f] for i in np.flatnonzero(fr > fr.max() - 25)])
    fq, P = sg.welch(X, fs=sr, nperseg=8192)
    lv = {fc: 10 * np.log10(P[(fq >= fc / 2 ** (1 / 6)) & (fq < fc * 2 ** (1 / 6))].sum() + 1e-20) for fc in REF}
    base = np.mean([lv[fc] - REF[fc] for fc in (315, 400, 500, 630, 800, 1000, 1250, 1600, 2000)])
    return {fc: lv[fc] - REF[fc] - base for fc in REF}


def filtre_timbre(ecart, part, sr, taps=4097):
    fcs = np.array(sorted(ecart)); g = np.array([-ecart[fc] * part for fc in fcs])
    g = np.convolve(np.r_[g[0], g, g[-1]], [0.25, 0.5, 0.25], mode="valid")           # lissage entre bandes voisines
    g = np.where(fcs < 300, np.clip(g, -4, 3), np.clip(g, -5, 6))
    grille = np.geomspace(20, sr / 2, 400)
    gg = np.interp(np.log(grille), np.log(fcs), g, left=0.0, right=g[-1])
    gg = np.where(grille < 100, gg * np.clip((grille - 60) / 40, 0, 1), gg)
    h = sg.firwin2(taps, np.r_[0, grille[:-1], sr / 2], np.r_[10 ** (gg[0] / 20), 10 ** (gg[:-1] / 20), 10 ** (gg[-2] / 20)], fs=sr)
    return h, dict(zip(fcs.tolist(), np.round(g, 1).tolist()))


def second_debruiteur(mono, sr=48000):
    """GTCRN, à 16 kHz : il se trompe sur d'autres voyelles que DPDFNet. Ne sert que sous 4 kHz."""
    import sherpa_onnx
    if "second" not in _dn:
        mc = sherpa_onnx.OfflineSpeechDenoiserModelConfig(gtcrn=sherpa_onnx.OfflineSpeechDenoiserGtcrnModelConfig(model=modele(SECOND, 4e5))); mc.num_threads = 2
        _dn["second"] = sherpa_onnx.OfflineSpeechDenoiser(sherpa_onnx.OfflineSpeechDenoiserConfig(model=mc))
    o = _dn["second"](np.ascontiguousarray(sg.resample_poly(mono, 16000, sr).astype(np.float32)), 16000)
    y = sg.resample_poly(np.asarray(o.samples, np.float32), sr, 16000); return np.pad(y, (0, max(0, len(mono) - len(y))))[:len(mono)].astype(np.float32)


ALLURES = (1.2, 1.35, 1.65, 1.8, 2.0, 2.25)


def reecouter(z, sr, passages, marge=6.0):
    """Un mot rendu tel quel revient avec le bruit du lieu, qui n'est plus nulle part ailleurs : on entend un bruit derrière la voix, le temps
    du mot. Accélérée, la même voyelle n'est plus prise pour un ronflement : le débruiteur réécoute chaque passage aux allures de ALLURES,
    GTCRN à l'allure normale, et chaque écoute donne un masque par fréquence. On garde le masque, ou l'union de deux, qui baisse le plus le
    bruit entre les harmoniques sans creuser la voix (0,7 dB sur le passage, 2 dB sur 20 ms). Rien d'assez bon : le passage reste tel quel.
    Renvoie (z corrigé, [(début, fin, bruit en moins en dB, voix en moins en dB)])."""
    N, H, M = 2048, 512, 4096; W = np.hanning(N + 1)[:-1]; w4 = np.hanning(M); f = np.fft.rfftfreq(N, 1 / sr); f4 = np.fft.rfftfreq(M, 1 / sr); bp = sg.butter(4, [100, 4000], btype="band", fs=sr, output="sos")
    stft = lambda x: np.array([np.fft.rfft(x[i:i + N] * W) for i in range(0, len(x) - N + 1, H)])

    def istft(S, n):
        y, w = np.zeros(n + N), np.zeros(n + N)
        for i, s in enumerate(S): y[i * H:i * H + N] += np.fft.irfft(s) * W; w[i * H:i * H + N] += W ** 2
        return (y / np.maximum(w, 1e-3))[:n]

    def lisser(G):                                                                                                   # sur le temps, puis sur la fréquence
        G = np.pad(G, ((1, 1), (1, 1)), "edge"); G = 0.2 * G[:-2] + 0.6 * G[1:-1] + 0.2 * G[2:]; return 0.25 * G[:, :-2] + 0.5 * G[:, 1:-1] + 0.25 * G[:, 2:]

    def accelere(x, k):
        q = int(round(k * 20)); y = debruiter(sg.resample_poly(x, 20, q).astype(np.float32), sr, 0.0); return np.pad(sg.resample_poly(y, q, 20), (0, len(x)))[:len(x)]

    def mesures(x):                                                                                                  # niveau de la voix, niveau par 20 ms, bruit entre les harmoniques (grave, médium)
        b = sg.sosfiltfilt(bp, x); t = sr // 50; k = len(b) // t; S = np.array([np.abs(np.fft.rfft(x[i:i + M] * w4)) for i in range(0, max(1, len(x) - M + 1), H)]); S = 20 * np.log10(S / (M / 4) + 1e-7)
        creux = [np.median(np.percentile(S[:, (f4 >= u) & (f4 < v)], 15, axis=1)) for u, v in ((300, 1500), (1500, 4000))]
        return 10 * np.log10((b ** 2).mean() + 1e-12), 10 * np.log10((b[:k * t].reshape(k, t) ** 2).mean(1) + 1e-12), 0.6 * creux[0] + 0.4 * creux[1]

    P = []
    for a, b in sorted(passages):                                                                                    # deux passages voisins n'en font qu'un : le bruit ne va pas et vient entre deux mots
        if P and a - P[-1][1] < 0.12: P[-1][1] = max(b, P[-1][1])
        else: P.append([a, b])
    z = np.array(z, np.float64); src = z.copy(); L = []; bloc = (0, 0); ecoutes = []
    for n, (a, b) in enumerate(P):
        i, j = max(N, int((a - 0.05) * sr)), min(len(z) - N, int((b + 0.05) * sr))
        if j - i < M: i = max(N, min(i, len(z) - N - M)); j = min(len(z) - N, i + M)
        if j + N > bloc[1]:                                                                                          # les passages proches se réécoutent d'un seul tenant : le débruiteur a besoin d'entendre le lieu autour
            m = n
            while m + 1 < len(P) and P[m + 1][0] - P[m][1] < 2 * marge: m += 1
            bloc = max(0, i - int(marge * sr)), min(len(z), max(j + N, int((P[m][1] + marge) * sr))); x = src[bloc[0]:bloc[1]].astype(np.float32)
            ecoutes = [second_debruiteur(x, sr)] + [accelere(x, k) for k in ALLURES]
        u, v = i - N - bloc[0], j + N - bloc[0]
        X = stft(src[i - N:j + N]); A = np.abs(X) + 1e-9; K = [np.minimum(1, np.abs(stft(c[u:v])) / A) for c in ecoutes]
        v0, t0, b0 = mesures(src[i:j]); fort = t0 > v0 - 8; mieux = (1.0, None, 0.0, 0.0)                                # moins d'un décibel de gagné : ne rien toucher
        for p in range(len(K)):
            for q in range(p, len(K)):
                G = np.maximum(lisser(np.maximum(K[p], K[q])), 10 ** (-14 / 20)); G[:, (f > 4200) | (f < 60)] = 1
                y = istft(X * G, j - i + 2 * N)[N:N + j - i]; v1, t1, b1 = mesures(y); note = b0 - b1 - 6 * max(0, v0 - v1 - 0.7) - 3 * max(0, float(np.max((t0 - t1)[fort])) - 2.0)
                if note > mieux[0]: mieux = (note, y, b0 - b1, v0 - v1)
        if mieux[1] is not None: z[i:j] = mieux[1]
        L.append((a, b, float(mieux[2]), float(mieux[3])))
    return z, L


def rendre_la_voix(y, z, sr, reecoute=True):
    """Le débruiteur prend une voyelle tenue (un « euh » qui dure, une fin de mot qui traîne) pour un ronflement et l'efface : la voix
    baisse d'un coup, une ou deux secondes. Là où le son d'origine z (même timbre) est voisé, bien au-dessus du bruit du lieu, et que y l'a baissé de plus de 4 dB,
    on reprend z sous 4 kHz, avec des fondus de 30 ms (au-dessus, y reste : la voyelle n'y est plus, le souffle si), une fois réécouté sans le
    bruit du lieu (reecouter). Renvoie (son, [(début, fin, baisse en dB)], [(début, fin, bruit en moins, voix en moins)])."""
    h, f = int(0.010 * sr), int(0.040 * sr); k = (len(z) - f) // h; q = 6                                            # voisement calculé à 8 kHz
    bz, by = (sg.sosfiltfilt(sg.butter(4, [100, 4000], btype="band", fs=sr, output="sos"), v) for v in (z, y))
    niv = lambda v: 10 * np.log10(np.convolve(v * v, np.ones(f) / f, "valid")[::h][:k] + 1e-12)
    Lz, Ly = niv(bz), niv(by); n = min(len(Lz), len(Ly)); Lz, Ly = Lz[:n], Ly[:n]; fond = np.percentile(Lz, 12); parole = np.percentile(Lz[Ly > np.percentile(Ly, 60)], 50)
    d = sg.decimate(sg.sosfiltfilt(sg.butter(4, [80, 1000], btype="band", fs=sr, output="sos"), z), q, ftype="fir"); sd = sr // q; hd, fd = h // q, f // q
    suspects = (Lz - Ly > 4) & (Lz > fond + 10) & (Lz > parole - 16); voise = np.zeros(n, bool)
    for i in np.flatnonzero(suspects):
        v = d[i * hd:i * hd + fd]; v = v - v.mean(); v = v * np.hanning(len(v)); c = np.correlate(v, v, "full")[len(v) - 1:]; w = np.correlate(np.hanning(len(v)), np.hanning(len(v)), "full")[len(v) - 1:]
        a, b = int(sd / 350), min(len(v) - 40, int(sd / 75)); r = (c[a:b] / (w[a:b] + 1e-9)) / (c[0] / w[0] + 1e-12); voise[i] = r.max() > 0.62
    m = np.convolve(voise, np.ones(15), "same") >= 1; m = np.convolve(m, np.ones(15), "same") >= 15                  # trous de moins de 0,15 s bouchés
    bords = np.flatnonzero(np.diff(np.r_[0, m.astype(np.int8), 0])).reshape(-1, 2); L = []; g = np.zeros(len(z), np.float32); r = int(0.030 * sr); rampe = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, r))
    for i0, i1 in bords:
        if voise[i0:i1].sum() < 8: continue                                                                          # moins de 80 ms effacés : rien à rendre
        a, b = max(0, i0 * h - r // 2), min(len(z), i1 * h + f + r // 2); u = np.ones(b - a); u[:r] = rampe[:len(u[:r])]; u[-r:] = np.minimum(u[-r:], rampe[::-1][-len(u[-r:]):]); g[a:b] = np.maximum(g[a:b], u)
        L.append((a / sr, b / sr, float(np.mean((Lz - Ly)[i0:i1][voise[i0:i1]]))))
    z, R = reecouter(z, sr, [(a, b) for a, b, _ in L]) if reecoute and L else (z, [])
    return y + g * sg.sosfiltfilt(sg.butter(4, 4000, btype="low", fs=sr, output="sos"), z - y), L, R


def voix_dans(clip, t0, t1):
    """y a-t-il une voix proche dans cette plage ? (le débruiteur ne garde que la parole : on compare ce qu'il en reste au son d'origine)"""
    sr, x = lire(f"{TRAVAIL}/c{clip}/audio48k.wav"); m = x.mean(1)[int(t0 * sr):int(t1 * sr)]
    return db(debruiter(m, sr, 0.0)) - db(m)


if __name__ == "__main__":
    if sys.argv[1] == "--voix":
        e = voix_dans(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
        print(f"{sys.argv[2]} {sys.argv[3]}-{sys.argv[4]} : voix à {e:.1f} dB du son complet ->", "quelqu'un parle, prendre le son d'un autre plan" if e > -10 else "pas de voix proche")
        sys.exit(0)
    for arg in sys.argv[1:]:
        p = arg.split(":"); clip = p[0]; r = dict(limite=float(p[1]) if len(p) > 1 else 18.0, eq=float(p[2]) if len(p) > 2 else 0.6)
        src = f"{TRAVAIL}/c{clip}/audio48k.wav"
        if not os.path.exists(src): continue
        sr, x = lire(src); m = x.mean(1)
        m, n = reparer_cretes(m); m = (m * 0.7).astype(np.float32)                      # marge pour les crêtes redessinées
        propre = debruiter(m, sr, 0.0)                                                   # voix seule : sert à mesurer le timbre
        y = debruiter(m, sr, r["limite"]) if r["limite"] else propre
        h, gains = filtre_timbre(ecart_timbre(propre, sr), r["eq"], sr)
        y = sg.sosfiltfilt(sg.butter(2, 80, btype="high", fs=sr, output="sos"), y)
        y = sg.fftconvolve(y, h, mode="same")
        z = sg.fftconvolve(sg.sosfiltfilt(sg.butter(2, 80, btype="high", fs=sr, output="sos"), m), h, mode="same")       # le son d'origine, au même timbre
        y, rendus, reecoutes = rendre_la_voix(y, z, sr)
        pk = float(np.abs(y).max())
        if pk > 0.98: y = y * (0.98 / pk)
        ecrire(f"{TRAVAIL}/c{clip}/audio48k_net.wav", np.stack([y, y], 1), sr)
        f = int(0.02 * sr); k = len(m) // f
        p10 = lambda z: float(np.percentile(20 * np.log10(np.sqrt((z[:k * f].reshape(k, f) ** 2).mean(1)) + 1e-9), 10))
        print(f"{clip} : {n} crêtes réparées ; fond sonore (10e centile) {p10(m):.1f} -> {p10(y):.1f} dB ; niveau {db(m):.1f} -> {db(y):.1f} dB ; crête {pk:.2f}")
        print("   correction de timbre (dB) :", json.dumps(gains))
        json.dump([[round(a, 3), round(b, 3), round(d, 1)] for a, b, d in rendus], open(f"{TRAVAIL}/c{clip}/voix_rendue.json", "w"))
        print(f"   voix rendue là où le débruiteur l'effaçait : {len(rendus)} passages, {sum(b - a for a, b, d in rendus):.1f} s (c{clip}/voix_rendue.json)")
        for a, b, d, v in reecoutes:
            print("   %7.2f - %7.2f s : %s" % (a, b, "réécouté, bruit du lieu baissé de %.0f dB (voix : %.1f dB)" % (d, -v) if d else "À ÉCOUTER : rendu avec le bruit du lieu, aucune réécoute ne l'enlève sans abîmer la voix"))
