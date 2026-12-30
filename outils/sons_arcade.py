#!/usr/bin/env python3
"""Les petits sons de jeu d'arcade du kit, entièrement calculés : points marqués, combo qui monte, combo perdu.
Usage : python3 sons_arcade.py        écrit les WAV dans le dossier sfx du kit, leurs fiches dans sons.json, et CREDITS.md
Des ondes carrées sans repliement (sommes d'harmoniques), aucune note reprise d'un jeu connu. Libres de droits."""
import json
import os
import subprocess
import sys
import wave

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
from sons import REF, SFX, SR, sonie_max


def onde(freqs, rapport):
    """Onde rectangulaire de rapport cyclique donné, à fréquence variable, sans repliement."""
    ph, y = 2 * np.pi * np.cumsum(freqs) / SR, np.zeros(len(freqs))
    for k in range(1, 40):
        garde = freqs * k < SR * 0.42
        if not garde.any():
            break
        y += np.where(garde, 2 / (np.pi * k) * np.sin(np.pi * k * rapport) * np.cos(k * ph), 0)
    return y


def note(f, duree, rapport=0.25, chute=9.0, attaque=0.002):
    n = int(duree * SR)
    t = np.arange(n) / SR
    fin = np.minimum(1, (duree - t) / 0.006)
    return onde(np.full(n, float(f)), rapport) * np.minimum(1, t / attaque) * np.exp(-chute * t) * np.maximum(0, fin)


def suite(notes, queue):
    """Des notes qui s'enchaînent ; la dernière résonne pendant « queue » secondes, avec un écho discret."""
    y = np.concatenate([note(f, d, chute=4) for f, d in notes[:-1]] + [note(notes[-1][0], queue, chute=13)])
    e = np.zeros(len(y) + int(0.09 * SR))
    e[:len(y)] += y
    e[int(0.09 * SR):] += 0.22 * y
    return e


def demi(f, n):
    return f * 2 ** (n / 12.0)


def points():
    return suite([(1046.5, 0.036), (1568.0, 0.036), (2093.0, 0)], 0.20)


def combo(marche):
    base = demi(587.33, [0, 3, 5, 8][marche])                 # chaque combo repart plus haut que le précédent
    return suite([(demi(base, k), 0.042) for k in (0, 4, 7)] + [(demi(base, 12), 0)], 0.24)


def perdu():
    pas = [392.0, 349.2, 311.1, 261.6, 220.0, 174.6, 130.8]
    y = np.concatenate([note(f, 0.062, rapport=0.5, chute=3) for f in pas])
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    bruit = np.repeat(np.random.default_rng(3).uniform(-1, 1, n // 40 + 1), 40)[:n] * np.exp(-16 * t) * 0.7
    return np.concatenate([y, bruit])


def main():
    faits = [("points", "points-1.wav", points(), "trois notes de jeu d'arcade, points marqués")]
    faits += [("combo", "combo-%d.wav" % (m + 1), combo(m), "arpège de jeu d'arcade, marche %d sur 4" % (m + 1)) for m in range(4)]
    faits += [("perdu", "perdu-1.wav", perdu(), "gamme qui dégringole, puis un souffle : combo perdu")]
    chemin = os.path.join(SFX, "sons.json")
    cat = json.load(open(chemin, encoding="utf-8"))
    noms = {f for _, f, _, _ in faits}
    cat["sons"] = [s for s in cat["sons"] if s["fichier"] not in noms]
    for role, fichier, y, titre in faits:
        y = y / np.abs(y).max() * 10 ** (-1 / 20.0)
        with wave.open(os.path.join(SFX, fichier), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes(np.round(y * 32767).astype(np.int16).tobytes())
        gain = 10 ** ((REF["pop"] - sonie_max(y)) / 20.0)
        cat["sons"].append({"role": role, "fichier": fichier, "duree": round(len(y) / SR, 3), "attaque": 0.0, "gain": round(float(gain), 4),
                            "titre": titre, "auteur": "calcul du kit", "licence": "libre (calculé par le kit)", "page": "sans page d'origine"})
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(json.dumps(cat, ensure_ascii=False, indent=1) + "\n")
    subprocess.run([sys.executable, os.path.join(ICI, "sons.py"), "credits"], check=True)
    for s in cat["sons"]:
        if s["fichier"] in noms:
            print("%-14s %.2f s  gain %.2f" % (s["fichier"], s["duree"], s["gain"]))


if __name__ == "__main__":
    main()
