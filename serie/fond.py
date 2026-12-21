"""Le bruit de fond sous les paroles, mesuré segment par segment dès que le montage est assemblé : ce que l'oreille entend entre deux mots.
Un souffle continu sous toute une interview (ventilation, nappe trop forte, voix mal nettoyée) ne se voit ni sur la sonie, ni sur les
crêtes, ni sur une planche. Il se voit ici : l'écart entre la voix et les creux entre les mots. Sous 30 dB d'écart, un souffle de
ventilation s'entend du début à la fin.
Usage : python3 fond.py dossier_episode [SON.wav] [--mini 30] [--garder RUSH,RUSH]
        python3 fond.py dossier_episode --baisser [--garder RUSH,RUSH]      baisse ce qui reste de bruit entre les mots, sans toucher aux mots :
                                              écrit base_net.wav, que mixage.py prend à la place de base.wav. --garder : rushs dont le
                                              son compte (une balle, un geste) et qui restent tels quels, comme les segments « nat »
Le dossier donne base.wav (la voix et l'ambiance, sans bruitage : sortie d'assemble.py), timemap.json (les segments) et words.json
(les mots calés). Un segment dit d'une traite n'a pas de creux où mesurer. Code 1 si un segment passe sous l'écart minimum."""
import json, sys, wave
import numpy as np

PAS = 0.02
SEUIL, PLANCHER, PENTE, MAXI = -21.0, -39.0, 1.8, 14.0        # par rapport à la voix : sous 21 dB d'écart on baisse, vers 39 dB d'écart, de 14 dB au plus


def lire(p):
    with wave.open(p) as w:
        sr, ch, wd = w.getframerate(), w.getnchannels(), w.getsampwidth(); b = np.frombuffer(w.readframes(w.getnframes()), np.uint8)
    if wd == 2: x = b.view(np.int16).astype(np.float32) / 2 ** 15
    elif wd == 4: x = b.view(np.int32).astype(np.float32) / 2 ** 31
    else: v = b.reshape(-1, 3).astype(np.int32); x = ((v[:, 0] | v[:, 1] << 8 | v[:, 2] << 16) << 8 >> 8).astype(np.float32) / 2 ** 23
    return x.reshape(-1, ch).mean(1), sr


def mesurer(ep, son=None, garder=()):
    """[(segment, début, fond, voix)] ; fond : médiane des creux, à 80 ms au moins de tout mot et 6 dB au moins sous la voix (un rire, un
    « euh » non transcrit n'est pas du bruit) ; None si la phrase est dite d'une traite"""
    x, sr = lire(son or f"{ep}/base.wav"); n = int(PAS * sr); k = len(x) // n
    e = 20 * np.log10(np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(1)) + 1e-9); t = (np.arange(k) + 0.5) * PAS
    dans, pres = np.zeros(k, bool), np.zeros(k, bool)
    for w in json.load(open(f"{ep}/words.json")): dans |= (t >= w["s"]) & (t < w["e"]); pres |= (t >= w["s"] - 0.08) & (t < w["e"] + 0.08)
    L = []
    for s in json.load(open(f"{ep}/timemap.json"))["segs"]:
        if s.get("kind", "voix") == "nat" or s["clip"] in garder: continue
        seg = (t >= s["out_a"] + 0.04) & (t < s["out_b"] - 0.04); voix = e[seg & dans]
        if len(voix) < 5: continue
        v = float(np.median(voix)); creux = e[seg & ~pres]; creux = creux[creux < v - 6]
        L.append((s["id"], s["out_a"], float(np.median(creux)) if len(creux) >= 6 else None, v))
    return L


def baisser(ep, garder=()):
    """les creux des segments de parole ramenés vers le plancher ; le gain remonte 25 ms avant la voix et redescend en 150 ms"""
    with wave.open(f"{ep}/base.wav") as w: par = w.getparams(); brut = w.readframes(w.getnframes())
    sr, wd, ch = par.framerate, par.sampwidth, par.nchannels; assert wd in (2, 4), "base.wav attendu en 16 ou 32 bits"
    ty, mx = (np.int16, 2 ** 15) if wd == 2 else (np.int32, 2 ** 31); x = np.frombuffer(brut, ty).astype(np.float64).reshape(-1, ch) / mx
    voix = float(np.median([l[3] for l in mesurer(ep, None, garder)])); seuil, plancher = voix + SEUIL, voix + PLANCHER; h = int(0.005 * sr); k = len(x) // h
    p = np.convolve((x[:k * h].mean(1).reshape(k, h) ** 2).mean(1), np.ones(6) / 6, "same"); e = 10 * np.log10(p + 1e-12)
    g = -np.clip(np.minimum((seuil - e) * PENTE, np.maximum(e - plancher, 0)), 0, MAXI); permis = np.zeros(k, bool); t = np.arange(k) * h / sr
    for s in json.load(open(f"{ep}/timemap.json"))["segs"]:
        if s.get("kind", "voix") != "nat" and s["clip"] not in garder: permis |= (t >= s["out_a"]) & (t < s["out_b"])
    g = np.where(permis, g, 0.0); g = np.array([g[i:i + 6].max() for i in range(k)])                 # regarde 25 ms devant : la première syllabe n'est pas mangée
    out, v, bas = np.empty(k), 0.0, h / sr / 0.150
    for i in range(k): v = g[i] if g[i] >= v else max(g[i], v - MAXI * bas); out[i] = v
    q = 10 ** (np.interp(np.arange(len(x)) / h, np.arange(k) + 0.5, np.convolve(np.pad(out, 2, "edge"), np.ones(5) / 5, "valid")) / 20); y = np.clip(x * q[:, None], -1, 1 - 1 / mx)
    with wave.open(f"{ep}/base_net.wav", "wb") as w: w.setparams(par); w.writeframes((y * mx).astype(ty).tobytes())
    print("base_net.wav : creux sous %.0f dB baissés vers %.0f dB (voix à %.0f), %.0f %% du temps de parole touché" % (seuil, plancher, voix, 100 * float((out[permis] < -1).mean())))


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(); p.add_argument("ep"); p.add_argument("son", nargs="?"); p.add_argument("--mini", type=float, default=30.0)
    p.add_argument("--garder", default=""); p.add_argument("--baisser", action="store_true"); o = p.parse_args(); mini, garder = o.mini, tuple(g for g in o.garder.split(",") if g)
    if o.baisser: baisser(o.ep, garder); sys.exit(0)
    L = mesurer(o.ep, o.son, garder); M = [l for l in L if l[2] is not None]; bas = [l for l in M if l[3] - l[2] < mini]
    for i, d, f, v in L: print("  %-6s %7.2f s   " % (i, d) + ("dit d'une traite" if f is None else "voix %6.1f dB   fond %6.1f dB   écart %4.1f dB%s" % (v, f, v - f, "   <- à nettoyer" if v - f < mini else "")))
    if not M: print("aucun creux assez long pour mesurer le fond"); sys.exit(0)
    print("écart médian entre la voix et le fond : %.1f dB ; %d segment(s) sur %d sous %.0f dB" % (float(np.median([v - f for _, _, f, v in M])), len(bas), len(M), mini)); sys.exit(1 if bas else 0)
