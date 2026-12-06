"""Transcription du montage, segment par segment : les mots sont horodatés dans le temps du montage.
Usage : python3 transcrire.py DOSSIER_EPISODE [DOSSIER_VERSION_PRECEDENTE]
Lit timemap.json et base.wav (faits par assemble.py), écrit words_raw.json et transcript_edit.txt, à relire pour écrire
sous_titres.py. Les segments de son naturel (kind="nat") ne sont pas transcrits. Avec le dossier d'une version précédente du
même épisode, un segment resté identique reprend ses mots, décalés : seuls les segments nouveaux ou modifiés repassent par
Parakeet (mots horodatés) et Whisper (texte de relecture). Modèles dans ~/models (kit/setup.sh ... --whisper)."""
import json, sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tw import words_window, whisper_text

EP = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("EP", "ep")
OLD = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("OLD")
W16 = f"{EP}/base16k.wav"
if not os.path.exists(W16) or os.path.getmtime(W16) < os.path.getmtime(f"{EP}/base.wav"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{EP}/base.wav", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", W16], check=True)
tm = json.load(open(f"{EP}/timemap.json"))
oseg, oraw = {}, []
if OLD:
    oseg = {s["id"]: s for s in json.load(open(f"{OLD}/timemap.json"))["segs"]}
    oraw = json.load(open(f"{OLD}/words_raw.json"))
allw, lines = [], []
for s in tm["segs"]:
    if s.get("kind") == "nat": continue
    o = oseg.get(s["id"]); a, b = s["out_a"], s["out_b"]
    if o and o["clip"] == s["clip"] and abs(o["a"] - s["a"]) < 1e-6 and abs(o["b"] - s["b"]) < 1e-3:
        d = a - o["out_a"]
        ws = [dict(w, s=round(w["s"] + d, 3), e=round(w["e"] + d, 3)) for w in oraw if w.get("seg") == s["id"]]
        lines.append(f"== {s['id']} repris de la version précédente (+{d:.2f}s), {len(ws)} mots")
    else:
        ws = words_window(W16, a, b)
        for w in ws: w["seg"] = s["id"]
        wt = whisper_text(W16, a, min(b, a + 29.5))
        lines.append(f"== {s['id']} [{a:.2f}-{b:.2f}]\n  P: " + " ".join(f"{w['w']}[{w['s']:.2f}]" for w in ws) + f"\n  W: {wt}")
    allw += ws
json.dump(allw, open(f"{EP}/words_raw.json", "w"), ensure_ascii=False, indent=0)
open(f"{EP}/transcript_edit.txt", "w").write("\n".join(lines))
print("\n".join(lines))
