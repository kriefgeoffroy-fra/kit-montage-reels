"""Calage des points de coupe sur les creux d'énergie du son. cut(clip, lo, hi) -> (instant le plus calme de la fenêtre, niveau en dB).
Usage : cuts.py ID t0 t1   (profil d'énergie toutes les 50 ms, pour choisir une coupe à l'œil)"""
import wave, numpy as np
from rushs import dossier
_c = {}
def env(clip):
    if clip not in _c:
        with wave.open(f"{dossier(clip)}/audio16k.wav") as w:
            sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        hop = int(0.005 * sr); win = int(0.03 * sr)
        c = np.concatenate([[0], np.cumsum(x ** 2)])
        idx = np.arange(0, len(x) - win, hop)
        e = 10 * np.log10((c[idx + win] - c[idx]) / win + 1e-12)
        _c[clip] = (e, 0.005, 0.015)
    return _c[clip]
def cut(clip, lo, hi, prefer="min"):
    e, hop, off = env(clip)
    i0, i1 = int((lo - off) / hop), int((hi - off) / hop)
    seg = e[max(0, i0):max(1, i1)]
    k = int(np.argmin(seg))
    t = (max(0, i0) + k) * hop + off
    return round(float(t), 3), round(float(seg[k]), 1)
def profile(clip, t0, t1, step=0.05):
    e, hop, off = env(clip); out = []
    t = t0
    while t < t1:
        i = int((t - off) / hop); out.append(f"{t:.2f}:{e[i]:.0f}"); t += step
    return " ".join(out)
if __name__ == "__main__":
    import sys
    print(profile(sys.argv[1], float(sys.argv[2]), float(sys.argv[3])))
