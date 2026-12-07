"""Transcription mot à mot horodatée (Parakeet via sherpa-onnx), plusieurs passes fusionnées.
Usage : python3 transcribe.py audio16k.wav silences.json words.json [dossier_modeles] [--whisper]
Sortie : words.json (liste de {w, s, e}) + words.txt, du même nom que la sortie (relecture, avec horodatage par ligne ; avec --whisper, aussi words_whisper.txt).
Réglé pour le français : la fusion des passes garde le bloc le moins anglais, la relecture Whisper est en français
(variable LANGUE pour une autre langue)."""
import json, wave, sys, re, os, time
import numpy as np
import sherpa_onnx

WAV, SIL, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
M = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else os.path.expanduser("~/models")
with wave.open(WAV) as w:
    sr = w.getframerate()
    pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
dur = len(pcm) / sr
cuts = [(a + b) / 2 for a, b in json.load(open(SIL))]
rec = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=f"{M}/parakeet/encoder.int8.onnx", decoder=f"{M}/parakeet/decoder.int8.onnx",
    joiner=f"{M}/parakeet/joiner.int8.onnx", tokens=f"{M}/parakeet/tokens.txt",
    num_threads=2, model_type="nemo_transducer", decoding_method="greedy_search")
EN = set("the and is are was of to in it has he she they we you that this with for on at by not his her its a an be very "
         "already got all these can day".split())


def en_ratio(txt):
    ws = re.findall(r"[a-zA-Z']+", txt.lower())
    return (sum(w in EN for w in ws) / len(ws)) if ws else 1


def chunks(max_len, min_len):
    out, t0 = [], 0.0
    while t0 < dur - 0.05:
        cands = [c for c in cuts if t0 + min_len < c <= t0 + max_len]
        t1 = cands[-1] if cands else min(t0 + max_len, dur)
        if dur - t1 < 4.0: t1 = dur
        out.append((t0, t1)); t0 = t1
    return out


def run_pass(max_len, min_len):
    segs = []
    for a, b in chunks(max_len, min_len):
        s = rec.create_stream(); s.accept_waveform(sr, pcm[int(a * sr):int(b * sr)]); rec.decode_stream(s)
        r = s.result
        words = []
        for tok, ts in zip(r.tokens, r.timestamps):
            if tok.startswith(" ") or not words:
                words.append({"w": tok.strip(), "s": round(a + ts, 3), "e": round(a + ts, 3)})
            else:
                words[-1]["w"] += tok; words[-1]["e"] = round(a + ts, 3)
        for k, wd in enumerate(words):
            nxt = words[k + 1]["s"] if k + 1 < len(words) else min(b, wd["s"] + 0.5)
            wd["e"] = round(min(max(wd["e"] + 0.12, wd["s"] + 0.12), nxt), 3)
        segs.append((a, b, en_ratio(r.text), words))
    return segs


t0 = time.time()
segs = []
for mx, mn in ((28.0, 8.0), (20.0, 7.0), (12.0, 5.0)):
    segs += run_pass(mx, mn)
    print(f"passe {mx}s faite ({time.time()-t0:.0f}s)", flush=True)
# fusion : à chaque instant, le bloc le plus français (le modèle bascule parfois en anglais)
t, words = 0.0, []
while t < dur - 0.5:
    cands = [s for s in segs if s[0] <= t + 0.3 and s[1] > t + 1.0]
    if not cands: t += 1; continue
    cands.sort(key=lambda s: (round(s[2], 2), -(s[1] - t)))
    a, b, r, ws = cands[0]
    for w in ws:
        if w["s"] >= t - 0.05 and (not words or w["s"] >= words[-1]["s"]) and w["w"]:
            if words and w["w"] == words[-1]["w"] and abs(w["s"] - words[-1]["s"]) < 0.05: continue
            words.append(w)
    t = b
json.dump(words, open(OUT, "w"), ensure_ascii=False)
lines, cur, start = [], [], 0.0
for w in words:
    if not cur: start = w["s"]
    cur.append(w["w"])
    if len(cur) >= 10 or w["w"].endswith((".", "!", "?")):
        lines.append(f"{start:7.2f}  " + " ".join(cur)); cur = []
if cur: lines.append(f"{start:7.2f}  " + " ".join(cur))
open(OUT.replace(".json", ".txt"), "w").write("\n".join(lines))
print(len(words), "mots ->", OUT)

if "--whisper" in sys.argv and os.path.isdir(f"{M}/whisper-turbo"):
    W = f"{M}/whisper-turbo"
    wr = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f"{W}/turbo-encoder.int8.onnx", decoder=f"{W}/turbo-decoder.int8.onnx",
                                                    tokens=f"{W}/turbo-tokens.txt", language=os.environ.get("LANGUE", "fr"), task="transcribe", num_threads=2, tail_paddings=800)
    out = []
    for a, b in chunks(26.0, 8.0):
        s = wr.create_stream(); s.accept_waveform(sr, pcm[int(a * sr):int(b * sr)]); wr.decode_stream(s)
        out.append(f"[{a:7.2f}-{b:7.2f}] {s.result.text.strip()}"); print(out[-1][:100], flush=True)
    open(OUT.replace(".json", "_whisper.txt"), "w").write("\n".join(out))
