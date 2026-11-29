"""Pauses d'un rush pour le découpage de la transcription : trames sous (P95 - 20 dB) pendant au moins 0,30 s."""
import sys, wave, json, numpy as np
from rushs import dossier
n = sys.argv[1]; wd = dossier(n)
with wave.open(f"{wd}/audio16k.wav") as w:
    sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
f = int(0.02 * sr); m = len(x) // f
db = 20 * np.log10(np.sqrt((x[:m * f].reshape(m, f) ** 2).mean(1) + 1e-12))
thr = float(np.percentile(db, 95)) - 20
quiet = db < thr; sil = []; i = 0
while i < m:
    if quiet[i]:
        j = i
        while j < m and quiet[j]: j += 1
        if (j - i) * 0.02 >= 0.30: sil.append((round(i * 0.02, 2), round(j * 0.02, 2)))
        i = j
    else: i += 1
json.dump(sil, open(f"{wd}/silences.json", "w")); json.dump({"thr": thr}, open(f"{wd}/sil_info.json", "w"))
print(n, "seuil %.1f dB" % thr, len(sil), "pauses, total %.1f s" % sum(b - a for a, b in sil))
