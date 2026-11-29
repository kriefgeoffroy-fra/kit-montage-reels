"""Voix d'un lieu bruyant (gymnase) : crêtes écrêtées réparées, bruit du lieu atténué (modèle DPDFNet 48 kHz, lancé par
sherpa-onnx), timbre rééquilibré vers la courbe moyenne de la parole. Écrit c<rush>/audio48k_net.wav, que assemble.py prend
pour les segments de parole quand l'EDL porte VOIX_NETTE = True ; les plans de jeu et la nappe gardent le son d'origine.
Usage : python3 voix_nette.py RUSH[:limite[:eq]] ...        limite : plafond d'atténuation du bruit en dB (18 par défaut, 10 pour
                                                             un lieu calme) ; eq : part de l'écart de timbre corrigée (0,6)
        python3 voix_nette.py --voix RUSH t0 t1             dit si quelqu'un parle près du téléphone dans cette plage d'un rush
                                                             (à vérifier avant de laisser le son d'un plan de coupe sous l'interview)"""
import os, sys, json, wave, subprocess
import numpy as np
import scipy.signal as sg
from scipy.interpolate import CubicSpline

MODELE = os.path.expanduser("~/models/denoise/dpdfnet2_48khz_hr.onnx")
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


def debruiter(mono, sr=48000, limite_db=0.0):
    """limite_db = 0 : débruitage complet ; sinon l'atténuation du bruit est plafonnée à cette valeur."""
    import sherpa_onnx
    if not (os.path.exists(MODELE) and os.path.getsize(MODELE) > 1e6):       # modèle pris une fois sur le dépôt de sherpa-onnx
        os.makedirs(os.path.dirname(MODELE), exist_ok=True)
        subprocess.run(["curl", "-sSL", "-A", "Mozilla/5.0", "-o", MODELE,
                        "https://github.com/k2-fsa/sherpa-onnx/releases/download/speech-enhancement-models/dpdfnet2_48khz_hr.onnx"], check=True)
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
        pk = float(np.abs(y).max())
        if pk > 0.98: y = y * (0.98 / pk)
        ecrire(f"{TRAVAIL}/c{clip}/audio48k_net.wav", np.stack([y, y], 1), sr)
        f = int(0.02 * sr); k = len(m) // f
        p10 = lambda z: float(np.percentile(20 * np.log10(np.sqrt((z[:k * f].reshape(k, f) ** 2).mean(1)) + 1e-9), 10))
        print(f"{clip} : {n} crêtes réparées ; fond sonore (10e centile) {p10(m):.1f} -> {p10(y):.1f} dB ; niveau {db(m):.1f} -> {db(y):.1f} dB ; crête {pk:.2f}")
        print("   correction de timbre (dB) :", json.dumps(gains))
