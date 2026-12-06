"""Transcription fine d'une fenêtre d'un rush : Parakeet (mots horodatés) + Whisper (texte de relecture).
Usage : tw.py CLIP t0 t1 [t0 t1 ...]   |  import : words_window(clip, t0, t1), whisper_text(clip, t0, t1)"""
import sys, os, wave, json
import numpy as np
import sherpa_onnx
from rushs import dossier
M = os.path.expanduser("~/models")
_rec = _wh = None
_cache = {}
def audio(clip):
    if clip not in _cache:
        p = clip if clip.endswith(".wav") else f"{dossier(clip)}/audio16k.wav"
        with wave.open(p) as w:
            sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            if w.getnchannels() > 1: x = x.reshape(-1, w.getnchannels()).mean(1)
        _cache[clip] = (sr, x)
    return _cache[clip]
def rec():
    global _rec
    if _rec is None:
        _rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"{M}/parakeet/encoder.int8.onnx", decoder=f"{M}/parakeet/decoder.int8.onnx",
            joiner=f"{M}/parakeet/joiner.int8.onnx", tokens=f"{M}/parakeet/tokens.txt", num_threads=2, model_type="nemo_transducer", decoding_method="greedy_search")
    return _rec
def wh():
    global _wh
    if _wh is None:
        W = f"{M}/whisper-turbo"
        _wh = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f"{W}/turbo-encoder.int8.onnx", decoder=f"{W}/turbo-decoder.int8.onnx",
            tokens=f"{W}/turbo-tokens.txt", language="fr", task="transcribe", num_threads=2, tail_paddings=800)
    return _wh
def words_window(clip, t0, t1):
    sr, x = audio(clip); a = t0
    s = rec().create_stream(); s.accept_waveform(sr, x[int(t0 * sr):int(t1 * sr)]); rec().decode_stream(s)
    r = s.result; words = []
    for tok, ts in zip(r.tokens, r.timestamps):
        if tok.startswith(" ") or not words: words.append({"w": tok.strip(), "s": round(a + ts, 3), "e": round(a + ts, 3)})
        else: words[-1]["w"] += tok; words[-1]["e"] = round(a + ts, 3)
    for k, wd in enumerate(words):
        nxt = words[k + 1]["s"] if k + 1 < len(words) else min(t1, wd["s"] + 0.5)
        wd["e"] = round(min(max(wd["e"] + 0.12, wd["s"] + 0.12), nxt), 3)
    return [w for w in words if w["w"]]
def whisper_text(clip, t0, t1):
    sr, x = audio(clip)
    s = wh().create_stream(); s.accept_waveform(sr, x[int(t0 * sr):int(t1 * sr)]); wh().decode_stream(s)
    return s.result.text.strip()
if __name__ == "__main__":
    clip = sys.argv[1]; v = [float(z) for z in sys.argv[2:]]
    for i in range(0, len(v), 2):
        t0, t1 = v[i], v[i + 1]
        ws = words_window(clip, t0, t1)
        print(f"== {clip} [{t0}-{t1}]")
        print("  P:", " ".join(f"{w['w']}[{w['s']:.2f}]" for w in ws))
        print("  W:", whisper_text(clip, t0, t1))
