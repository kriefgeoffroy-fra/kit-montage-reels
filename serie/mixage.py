"""Son final d'un épisode quand la voix a été nettoyée (voix_nette.py) : remplace le son du rendu de build_serie.py, dont la
normalisation glissante remonte l'ambiance dans les silences d'une voix propre. Ici : compression légère, un gain fixe qui
amène voix et ambiances à -14 LUFS, les bruitages de l'habillage, un limiteur. L'image du rendu est gardée telle quelle.
Usage : python3 mixage.py DOSSIER_EPISODE SORTIE.mp4      (après build_serie.py ... all)"""
import sys, os, json, subprocess, wave, importlib.util, re
import numpy as np

EP, OUT = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("plan", f"{EP}/plan.py"); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
P = plan.PLAN
MAIN = P.get("clip_end") or float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", P["source"]],
                                                 capture_output=True, text=True).stdout)
SR = 48000
VIDEO = f"{EP}/{P['output']}.mp4"
TMP = f"{EP}/{P.get('name', 'out')}"


def lire(path):
    with wave.open(path) as w:
        assert w.getframerate() == SR, path
        ch = w.getnchannels(); wd = w.getsampwidth(); raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype={2: np.int16, 4: np.int32}[wd]).astype(np.float32) / float(2 ** (8 * wd - 1))
    x = x.reshape(-1, ch)
    return np.repeat(x, 2, axis=1) if ch == 1 else x[:, :2]


def cale(x, n):
    return np.concatenate([x, np.zeros((max(0, n - len(x)), 2), np.float32)])[:n]


# le son du montage ; base_net.wav (fond.py --baisser) le remplace tant qu'il est plus récent que lui
BASE = f"{EP}/base.wav"
if os.path.exists(f"{EP}/base_net.wav") and os.path.getmtime(f"{EP}/base_net.wav") >= os.path.getmtime(BASE): BASE = f"{EP}/base_net.wav"
print("son :", os.path.basename(BASE))
# 1. voix et ambiances : compression légère, mesure, gain fixe vers -14 LUFS
COMP = "acompressor=threshold=0.09:ratio=2:attack=10:release=160:makeup=1"
r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", BASE, "-af", f"{COMP},loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                    "-f", "null", "-"], capture_output=True, text=True).stderr
mes = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r, re.S).group(0))
gain = -14.0 - float(mes["input_i"])
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", BASE, "-af", f"{COMP},volume={gain:.2f}dB,aresample={SR}", "-c:a", "pcm_s24le", "-f", "wav", f"{TMP}/voix.wav"],
               check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{TMP}/voix.wav", "-c:a", "pcm_s32le", f"{TMP}/voix32.wav"], check=True)
n = int(round(MAIN * SR))
voix = cale(lire(f"{TMP}/voix32.wav"), n); os.remove(f"{TMP}/voix32.wav")
sfx = cale(lire(f"{TMP}/sfx.wav"), n)
t = np.arange(n, dtype=np.float64) / SR
print("voix : %.1f LUFS mesurés, gain %.1f dB, crête vraie d'origine %s dBTP" % (float(mes["input_i"]), gain, mes["input_tp"]))

mix = voix + sfx
pk = float(np.abs(mix).max()); ipk = int(np.abs(mix).max(axis=1).argmax()); print("crête du mélange %.2f à %.2f s" % (pk, ipk / SR))
assert pk * 0.25 < 1.0, "mélange trop fort pour l'écriture en 16 bits"
with wave.open(f"{TMP}/mix.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(mix * 0.25, -1, 1) * 32767).astype(np.int16).tobytes())
# (écrit 12 dB plus bas pour ne rien écrêter avant le limiteur ; le niveau est rendu juste avant lui)

# 3. l'image du rendu est gardée telle quelle, seul le son est remplacé
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", VIDEO, "-i", f"{TMP}/mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-af", "volume=4.0,alimiter=limit=0.86:level=false:attack=3:release=60", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", str(SR),
                "-map_metadata", "-1", "-map_metadata:s:v", "-1", "-map_metadata:s:a", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                "-movflags", "+faststart", "-t", f"{MAIN:.3f}", OUT], check=True)
# journal des bruitages (oreilles.py synchro) : mêmes sons, mêmes instants que le rendu de build_serie.py
if os.path.exists(f"{TMP}/bruitages.json"):
    d = json.load(open(f"{TMP}/bruitages.json", encoding="utf-8"))
    json.dump(d, open(os.path.splitext(OUT)[0] + ".bruitages.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("fini ->", OUT)
