"""Repère les paroles chantées dans le mp3 fourni : mots horodatés (Parakeet) et énergie de la voix.
Usage : python3 reperer.py MUSIQUE.mp3 [secondes à lire, 45 par défaut]"""
import os, subprocess, sys
import numpy as np
import sherpa_onnx

src = sys.argv[1]
dur = float(sys.argv[2]) if len(sys.argv) > 2 else 45.0
M = os.path.expanduser("~/models/parakeet")
pcm = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-t", str(dur), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                   capture_output=True, check=True).stdout, np.float32)
rec = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=f"{M}/encoder.int8.onnx", decoder=f"{M}/decoder.int8.onnx", joiner=f"{M}/joiner.int8.onnx",
    tokens=f"{M}/tokens.txt", num_threads=2, model_type="nemo_transducer", decoding_method="greedy_search")
for a in range(0, int(dur), 15):                     # morceaux de 15 s qui se chevauchent de 5 s
    b = min(len(pcm) / 16000, a + 20)
    s = rec.create_stream(); s.accept_waveform(16000, pcm[int(a * 16000):int(b * 16000)]); rec.decode_stream(s)
    mots, cur = [], None
    for tok, t in zip(s.result.tokens, s.result.timestamps):
        if tok.startswith(" ") or cur is None:
            cur = [tok.strip(), a + t]; mots.append(cur)
        else:
            cur[0] += tok
    print(f"[{a:5.1f}-{b:5.1f}] " + " ".join(f"{w}@{t:.2f}" for w, t in mots))
# énergie par quart de seconde (repère des entrées de la voix et des silences)
x = pcm[: int(min(dur, 20) * 16000)]
for k in range(0, len(x) // 4000):
    e = 20 * np.log10(np.sqrt(np.mean(x[k * 4000:(k + 1) * 4000] ** 2)) + 1e-9)
    print(f"{k / 4:5.2f} {e:6.1f} " + "#" * max(0, int((e + 60) / 1.5)))
