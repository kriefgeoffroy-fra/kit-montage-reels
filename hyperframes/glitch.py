"""Glitch : l'image qui saute, pour la signature en vagues ou une fin de vidéo.

Un glitch est une suite d'images : pour chacune, une force de 0 (image nette) à 1. Sur une image glitchée, les couches
rouge et bleue se décalent, des bandes horizontales glissent, quelques blocs aux couleurs de la signature apparaissent, et
des lignes de balayage foncent l'image. Tout est tiré au sort avec une graine par image : le même rendu à chaque fois.
Le son suit l'image, image par image : un éclat numérique (onde carrée à une hauteur tirée au sort, ou souffle réduit à
quelques niveaux) sur chaque image glitchée, rien sur les images nettes. Fabriqué ici, sans droits à régler.

Deux usages :
  - poser.py --glitch : la signature en vagues saute à son arrivée, puis une fois quand elle est complète (GLITCHS_FIN) ;
    seul le calque des vagues est glitché, le plan dessous continue de se flouter normalement.
  - depuis un script de montage : glitch(image, graine, force) sur une image RVB, son_glitch(motif, sortie, graine).

Usage en ligne de commande (essai) :
  python3 glitch.py calque fin.mov fin_glitch.mov     le calque transparent glitché aux instants de GLITCHS_FIN
"""
import os
import subprocess
import sys
import wave

import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 48000
# (instant en secondes depuis le départ de la signature, force image par image) : à l'arrivée des vagues, puis sur la
# signature complète ; la fin reste nette (c'est l'image qu'on voit si la vidéo s'arrête dessus)
GLITCHS_FIN = [(0.03, [1, 0.7, 0, 1, 0.5, 1, 0.3, 0]),
               (2.30, [0.8, 0, 1, 0.6, 0, 1, 0.4])]
COULEURS = np.array([[78, 205, 196], [255, 107, 107], [255, 255, 255], [26, 26, 46]], np.float32)  # couleurs 1 et 2, blanc, encre
GAIN_SON = 0.25                 # sous une voix à -18 LUFS avant la normalisation finale (momentané vers -19 LUFS)


def _tirages(graine, force):
    """Les tirages d'une image : décalage des couleurs, bandes qui glissent, blocs. Le même pour une image RVB et RVBA."""
    rng = np.random.default_rng(graine)
    dx = max(1, int(rng.integers(8, 26) * force))
    bandes = []
    for _ in range(int(rng.integers(4, 9))):
        h = int(rng.integers(10, 120))
        y = int(rng.integers(0, H - h))
        bandes.append((y, h, int(rng.integers(-160, 160) * force)))
    blocs = []
    for _ in range(int(rng.integers(1, 5) * force)):
        bw, bh = int(rng.integers(60, 320)), int(rng.integers(6, 36))
        x0, y0 = int(rng.integers(0, W - bw)), int(rng.integers(0, H - bh))
        blocs.append((x0, y0, bw, bh, int(rng.integers(0, 4))))
    return dx, bandes, blocs


def glitch(img, graine, force):
    """Glitch d'une image RVB (H x L x 3, flottants de 0 à 255)."""
    dx, bandes, blocs = _tirages(graine, force)
    out = img.copy()
    out[:, :, 0] = np.roll(img[:, :, 0], dx, axis=1)
    out[:, :, 2] = np.roll(img[:, :, 2], -dx, axis=1)
    for y, h, s in bandes:
        out[y:y + h] = np.roll(out[y:y + h], s, axis=1)
    for x0, y0, bw, bh, c in blocs:
        out[y0:y0 + bh, x0:x0 + bw] = COULEURS[c]
    out[::4] *= 1 - 0.18 * force
    return out


def glitch_calque(rgba, graine, force):
    """Glitch d'un calque transparent (H x L x 4, flottants de 0 à 255) : mêmes tirages, couleurs décalées avec leur
    transparence, pour que les franges rouge et bleue débordent autour des formes comme sur une image pleine."""
    dx, bandes, blocs = _tirages(graine, force)
    a = rgba[:, :, 3] / 255.0
    pre = rgba[:, :, :3] * a[:, :, None]                       # couleurs prémultipliées
    ar, ab = np.roll(a, dx, axis=1), np.roll(a, -dx, axis=1)
    alpha = np.maximum(np.maximum(a, ar), ab)
    out = np.zeros_like(rgba)
    out[:, :, 0] = np.roll(pre[:, :, 0], dx, axis=1)
    out[:, :, 1] = pre[:, :, 1]
    out[:, :, 2] = np.roll(pre[:, :, 2], -dx, axis=1)
    sur = np.maximum(alpha, 1e-6)[:, :, None]
    out[:, :, :3] = np.clip(out[:, :, :3] / sur, 0, 255)
    out[:, :, 3] = alpha * 255
    for y, h, s in bandes:
        out[y:y + h] = np.roll(out[y:y + h], s, axis=1)
    for x0, y0, bw, bh, c in blocs:
        out[y0:y0 + bh, x0:x0 + bw, :3] = COULEURS[c]
        out[y0:y0 + bh, x0:x0 + bw, 3] = 255
    out[::4, :, :3] *= 1 - 0.18 * force
    return out


def son_glitch(motif, sortie, graine):
    """Le son d'un glitch, image par image comme l'image, écrit en WAV stéréo 48 kHz (crête à -6 dBFS)."""
    from scipy.signal import butter, lfilter
    rng = np.random.default_rng(graine)
    n, a = int(SR / FPS), int(0.002 * SR)
    morceaux = []
    for f in motif:
        if f <= 0:
            morceaux.append(np.zeros((n, 2), np.float32))
            continue
        if rng.random() < 0.5:
            x = 0.5 * np.sign(np.sin(2 * np.pi * rng.uniform(280, 2200) * np.arange(n) / SR))
        else:
            pas = int(rng.integers(6, 24))
            x = 0.7 * np.repeat(np.round(rng.uniform(-1, 1, n // pas + 1) * 4) / 4, pas)[:n]
        env = np.ones(n)
        env[:a], env[-a:] = np.linspace(0, 1, a), np.linspace(1, 0, a)
        x = x * env * f
        pan = rng.uniform(-0.5, 0.5)
        morceaux.append(np.stack([x * (1 - pan), x * (1 + pan)], axis=1).astype(np.float32))
    b, c = butter(2, 9000 / (SR / 2))                         # le plus aigu adouci
    y = lfilter(b, c, np.vstack(morceaux), axis=0)
    y *= 0.5 / max(1e-9, float(np.abs(y).max()))
    with wave.open(sortie, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())


def calque(entree, sortie, glitchs=GLITCHS_FIN):
    """Recopie un calque transparent (MOV ProRes 4444 de rendre.py) en glitchant les images des glitchs donnés."""
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", entree, "-vf",
                            "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgba", "-f", "rawvideo", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "%dx%d" % (W, H),
                            "-r", str(FPS), "-i", "-", "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuva444p12le",
                            "-c:v", "prores_ks", "-profile:v", "4444", "-color_primaries", "bt709", "-color_trc", "bt709",
                            "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    debuts = [(int(round(t * FPS)), motif) for t, motif in glitchs]
    i = 0
    while True:
        raw = dec.stdout.read(W * H * 4)
        if len(raw) < W * H * 4:
            break
        img = np.frombuffer(raw, np.uint8).reshape(H, W, 4).astype(np.float32)
        for i0, motif in debuts:
            k = i - i0
            if 0 <= k < len(motif) and motif[k] > 0:
                img = glitch_calque(img, 1000 + i, motif[k])
        enc.stdin.write(np.clip(img + 0.5, 0, 255).astype(np.uint8).tobytes())
        i += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if enc.returncode or i == 0:
        raise SystemExit("glitch : calque illisible ou rendu échoué (%s)" % entree)
    return i


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "calque":
        print("%s : %d images" % (sys.argv[3], calque(sys.argv[2], sys.argv[3])))
    else:
        sys.exit(__doc__)
