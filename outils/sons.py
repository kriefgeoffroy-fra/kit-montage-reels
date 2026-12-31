#!/usr/bin/env python3
"""Tri et rangement des bruitages du kit de montage.

  python3 sons.py analyser DEPOT [--planches DOSSIER]   mesure chaque candidat de DEPOT/candidats.json, planches à lire
  python3 sons.py ranger DEPOT ROLE NUMERO [--debut S] [--fin S] [--impact S] [--avec N] [--nom NOM]   range un candidat dans sfx
  python3 sons.py credits                               réécrit CREDITS.md depuis sons.json

DEPOT : la branche depot-sons clonée (git clone --depth 1 --branch depot-sons ...), ou le dossier fabriques d'oreilles.py.
Un son rangé est coupé au début de son attaque, allégé de sa traîne, normalisé à -1 dBFS en WAV 48 kHz sans
métadonnées. Son « gain » dans sons.json le cale sur la sonie de l'ancien bruitage synthétisé du même rôle :
les gains des plans de montage (boom 0,45, whoosh 0,28, pop 0,35 à 0,40) restent valables tels quels.
Besoin : ffmpeg, numpy ; Pillow pour les planches ; scipy facultatif (accélère la mesure)."""
import argparse, json, os, re, subprocess, sys
import numpy as np

SR = 48000
ICI = os.path.dirname(os.path.abspath(__file__))
SFX = os.path.normpath(os.path.join(ICI, "..", "sfx"))
# Sonie momentanée maximale (LUFS, stéréo) des bruitages synthétisés de vidlib.py, à gain 1 : la référence de calage.
REF = {"boom": -4.55, "whoosh": -19.45, "pop": -21.16, "tampon": -21.16}
# Un boom bref aurait besoin de plus : au gain 0,45 des plans, sa crête passerait 0,94 et grésillerait.
PLAFOND = {"boom": 2.34}
_K = (([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]),
      ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]))


def lire(chemin):
    """Fichier audio quelconque -> float32 (n, canaux), 48 kHz, une ou deux voies."""
    ch = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                         "-of", "csv=p=0", chemin], capture_output=True, text=True).stdout.strip()
    ch = min(int((re.findall(r"\d+", ch) or [1])[0]), 2)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", chemin, "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.float32).reshape(-1, ch).copy()


def _filtre(b, a, x):
    try:
        from scipy.signal import lfilter
        return lfilter(b, a, x, axis=0)
    except ImportError:
        y = np.zeros_like(x); x1 = x2 = y1 = y2 = np.zeros(x.shape[1])
        for i in range(len(x)):
            y[i] = b[0] * x[i] + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
            x2, x1, y2, y1 = x1, x[i], y1, y[i]
        return y


def sonie_max(x, fen=0.4):
    """Sonie momentanée maximale (fenêtre de 400 ms, pondération K de la BS.1770), en LUFS ; une voie compte double."""
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[:, None]
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)       # au montage, un son mono part sur les deux voies
    n = int(fen * SR)
    x = np.concatenate([np.zeros((n, 2)), x, np.zeros((n, 2))])
    for b, a in _K:
        x = _filtre(b, a, x)
    p = (x ** 2).sum(axis=1)
    c = np.concatenate([[0.0], np.cumsum(p)])
    i = np.arange(0, len(p) - n + 1, int(0.01 * SR))
    return float(-0.691 + 10 * np.log10((c[i + n] - c[i]).max() / n + 1e-12))


def enveloppe(x, pas=0.0025, fen=0.005):
    m = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    h, w = int(pas * SR), int(fen * SR)
    c = np.concatenate([[0.0], np.cumsum(m.astype(np.float64) ** 2)])
    i = np.arange(0, max(1, len(m) - w), h)
    return np.sqrt((c[np.minimum(i + w, len(m))] - c[i]) / w), pas


def mesures(x):
    env, pas = enveloppe(x)
    pic = env.max() + 1e-12
    db = 20 * np.log10(env / pic + 1e-12)
    actif = np.where(db > -40)[0]
    debut, fin = int(actif[0]), int(np.where(db > -50)[0][-1])
    att = (int(np.argmax(env)) - debut) * pas
    # événements distincts : zones au-dessus de -22 dB séparées d'au moins 80 ms
    haut = np.where(db > -22)[0]
    evts = 1 + int(np.sum(np.diff(haut) * pas > 0.08)) if len(haut) else 0
    a, b = int(debut * pas * SR), int(min(len(x), (fin * pas + 0.02) * SR))
    seg = x[a:b].mean(axis=1) if x.ndim == 2 else x[a:b]
    nf = 4096
    seg = np.pad(seg, (0, max(0, nf - len(seg))))
    trames = [seg[i:i + nf] * np.hanning(nf) for i in range(0, len(seg) - nf + 1, nf // 2)]
    P = np.mean([np.abs(np.fft.rfft(t)) ** 2 for t in trames], axis=0)
    f = np.fft.rfftfreq(nf, 1 / SR)
    tot = P.sum() + 1e-12
    avant = db[:max(0, debut - 4)]
    return {"pic_dbfs": round(20 * np.log10(np.abs(x).max() + 1e-12), 1), "debut": round(debut * pas, 3),
            "utile": round((fin - debut) * pas, 3), "attaque_ms": round(att * 1000), "evenements": evts,
            "centre_hz": int((f * P).sum() / tot), "graves": round(float(P[f < 150].sum() / tot), 2),
            "aigus": round(float(P[f > 4000].sum() / tot), 2),
            "fond_db": round(float(np.median(avant)), 1) if len(avant) > 8 else None,
            "sonie": round(sonie_max(x[a:b]), 1), "voies": x.shape[1] if x.ndim == 2 else 1}


def _couleurs(v):
    """0..1 -> dégradé fond / accent / blanc (planches)."""
    v = np.clip(v, 0, 1)[..., None]
    fond, accent, blanc = np.array([21, 23, 28]), np.array([62, 198, 255]), np.array([250, 247, 240])
    return np.where(v < 0.6, fond + (accent - fond) * (v / 0.6), accent + (blanc - accent) * ((v - 0.6) / 0.4)).astype(np.uint8)


def planche(role, lignes, sortie):
    from PIL import Image, ImageDraw
    L, H, G = 1400, 110, 520
    im = Image.new("RGB", (L, H * len(lignes) + 30), (8, 16, 28))
    d = ImageDraw.Draw(im)
    d.text((10, 8), f"{role} : forme d'onde (gauche, 1,5 s) et spectrogramme 30 Hz-16 kHz (droite, 1,5 s)", fill=(62, 198, 255))
    for k, (num, titre, x, m) in enumerate(lignes):
        y0 = 30 + k * H
        mono = x.mean(axis=1)
        a = int(max(0, m["debut"] - 0.02) * SR)
        seg = mono[a:a + int(1.5 * SR)]
        seg = np.pad(seg, (0, int(1.5 * SR) - len(seg)))
        col = seg[: (len(seg) // G) * G].reshape(G, -1)
        haut, bas = col.max(axis=1), col.min(axis=1)
        mx = max(np.abs(seg).max(), 1e-6)
        for i in range(G):
            d.line([(i, y0 + H // 2 - haut[i] / mx * 40), (i, y0 + H // 2 - bas[i] / mx * 40)], fill=(62, 198, 255))
        nf, h = 1024, 256
        tr = np.array([seg[i:i + nf] * np.hanning(nf) for i in range(0, len(seg) - nf, h)])
        S = 20 * np.log10(np.abs(np.fft.rfft(tr, axis=1)) + 1e-9)
        f = np.fft.rfftfreq(nf, 1 / SR)
        lf = np.geomspace(30, 16000, H - 10)
        idx = np.clip(np.searchsorted(f, lf), 0, len(f) - 1)
        S = S[:, idx].T[::-1]
        S = (S - (S.max() - 70)) / 70
        spec = Image.fromarray(_couleurs(S)).resize((L - G - 20, H - 10))
        im.paste(spec, (G + 10, y0 + 5))
        texte = (f"{num:02d} {titre[:46]}\n{m['utile']} s  attaque {m['attaque_ms']} ms  {m['evenements']} évén.  "
                 f"centre {m['centre_hz']} Hz  graves {m['graves']}  aigus {m['aigus']}  sonie {m['sonie']}  fond {m['fond_db']}")
        d.text((6, y0 + 4), texte, fill=(255, 255, 255))
        d.line([(0, y0 + H - 1), (L, y0 + H - 1)], fill=(40, 52, 70))
    im.save(sortie)
    return sortie


def analyser(depot, dossier_planches=None):
    cands = json.load(open(f"{depot}/candidats.json", encoding="utf-8"))["candidats"]
    par_role = {}
    for c in cands:
        x = lire(f"{depot}/{c['fichier']}")
        m = mesures(x)
        num = int(re.match(r"\w+/(\d+)", c["fichier"]).group(1))
        par_role.setdefault(c["role"], []).append((num, c.get("titre") or c["fichier"], x, m))
        print(f"{c['fichier'][:50]:50} {m['utile']:5.2f}s att {m['attaque_ms']:4d}ms év {m['evenements']:2d} "
              f"centre {m['centre_hz']:5d}Hz graves {m['graves']:.2f} aigus {m['aigus']:.2f} sonie {m['sonie']:6.1f} "
              f"fond {m['fond_db']} voies {m['voies']}", flush=True)
    if dossier_planches:
        os.makedirs(dossier_planches, exist_ok=True)
        for role, lignes in par_role.items():
            print("planche", planche(role, lignes, f"{dossier_planches}/{role}.png"))


def ecrire_wav(x, chemin):
    """float32 (n, canaux) -> WAV 16 bits 48 kHz, sans métadonnées (bitexact)."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(x.shape[1]), "-i", "-",
                    "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", chemin],
                   input=np.ascontiguousarray(x, np.float32).tobytes(), check=True)


def catalogue():
    try:
        return json.load(open(f"{SFX}/sons.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {"note": "Bruitages du kit de montage, rangés par outils/sons.py. gain : calage sur la sonie de l'ancien "
                        "bruitage synthétisé du même rôle. attaque : instant de l'impact dans le fichier, en secondes ; "
                        "au montage, l'impact d'un boom, d'un pop ou d'un tampon tombe pile sur l'instant demandé.",
                "sons": []}


def _candidat(cands, role, num):
    return next(c for c in cands if c["role"] == role and c["fichier"].startswith(f"{role}/{num:02d}-"))


def _detoure(x, debut=None, fin=None):
    """Coupe éventuelle, puis du début de l'attaque à la fin de la traîne ; dit si la fin est franche (coupée)."""
    if debut is not None or fin is not None:
        x = x[int((debut or 0) * SR): int(fin * SR) if fin else None]
    m = mesures(x)
    a = max(0, int((m["debut"] - 0.003) * SR))
    b = min(len(x), int((m["debut"] + m["utile"] + 0.03) * SR))
    env, pas = enveloppe(x[a:b])
    franche = 20 * np.log10(env[-8:].max() / (env.max() + 1e-12) + 1e-12) > -45
    return x[a:b].astype(np.float64), franche


def _pic(x):
    env, pas = enveloppe(x)
    return int(np.argmax(env) * pas * SR)


def ranger(depot, role, num, debut=None, fin=None, nom=None, avec=None, avec_gain=-6.0, impact=None):
    """avec : numéro d'un second candidat du même rôle, glissé dessous (pics alignés), avec_gain dB plus bas.
    impact : l'instant qui compte, en secondes, quand ce n'est pas le pic mesuré (une montée : là où elle arrive)."""
    cands = json.load(open(f"{depot}/candidats.json", encoding="utf-8"))["candidats"]
    sources = [_candidat(cands, role, num)]
    x, franche = _detoure(lire(f"{depot}/{sources[0]['fichier']}"), debut, fin)
    if avec:
        sources.append(_candidat(cands, role, avec))
        y, _ = _detoure(lire(f"{depot}/{sources[1]['fichier']}"))
        x *= 1 / (np.abs(x).max() + 1e-12)
        y *= 10 ** (avec_gain / 20) / (np.abs(y).max() + 1e-12)
        if x.shape[1] != y.shape[1]:
            x, y = (np.repeat(z, 2, axis=1) if z.shape[1] == 1 else z for z in (x, y))
        d = _pic(x) - _pic(y)                               # aligne les deux impacts
        y = np.concatenate([np.zeros((max(d, 0), y.shape[1])), y[max(-d, 0):]])
        n = max(len(x), len(y))
        x = np.pad(x, ((0, n - len(x)), (0, 0))) + np.pad(y, ((0, n - len(y)), (0, 0)))
    if x.shape[1] == 2 and np.abs(x[:, 0] - x[:, 1]).max() < 1e-3:
        x = x[:, :1]                                        # faux stéréo : une seule voie
    x -= x.mean(axis=0)                                     # composante continue
    n_in = int(0.002 * SR)
    n_out = min(int((0.3 if franche else 0.025) * SR), len(x) // 3)   # fin coupée : fondu plus long
    x[:n_in] *= np.linspace(0, 1, n_in)[:, None]
    x[-n_out:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n_out)))[:, None]
    x *= 10 ** (-1 / 20) / (np.abs(x).max() + 1e-12)        # crête à -1 dBFS
    cat = catalogue()
    deja = [s for s in cat["sons"] if s["role"] == role]
    nom = nom or f"{role}-{len(deja) + 1}"
    fichier = f"{nom}.wav"
    ecrire_wav(x.astype(np.float32), f"{SFX}/{fichier}")
    joint = lambda cle: " + ".join(str(s.get(cle)) for s in sources) if any(s.get(cle) for s in sources) else None
    son = {"role": role, "fichier": fichier, "duree": round(len(x) / SR, 3), "attaque": round(_pic(x) / SR if impact is None else impact, 3),
           "gain": round(min(PLAFOND.get(role, 99.0), 10 ** ((REF.get(role, REF["pop"]) - sonie_max(x)) / 20)), 4),
           "titre": joint("titre"), "auteur": joint("auteur"), "licence": joint("licence"),
           "page": joint("page"),
           {"earshot": "earshot", "banque": "banque"}.get(str(sources[0].get("id", "")).split(":")[0], "openverse"): joint("id")}
    cat["sons"] = [s for s in cat["sons"] if s["fichier"] != fichier] + [{k: v for k, v in son.items() if v is not None}]
    cat["sons"].sort(key=lambda s: (s["role"], s["fichier"]))
    with open(f"{SFX}/sons.json", "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=1)
        f.write("\n")
    credits()
    print(f"{fichier} : {son['duree']} s, impact à {son['attaque']} s, gain {son['gain']}, {son['titre']} ({son['auteur']})")


def credits():
    cat = catalogue()
    lignes = ["# Crédits des bruitages", "",
              "Sons trouvés sur Openverse ou pris dans le dépôt Barty-Bart/motion-graphics, sous licence CC0 (domaine public), ou "
              "fabriqués pour le kit, par earshot (outils/oreilles.py) ou par calcul : aucun crédit n'est exigé dans les vidéos.",
              "La liste reste ici pour retrouver chaque son et son auteur.", ""]
    for s in cat["sons"]:
        lic = s.get("licence") or "?"
        lic = lic.upper() if re.fullmatch(r"[\w.-]+( \+ [\w.-]+)*", lic) else lic   # cc0 -> CC0 ; une licence en clair reste telle quelle
        lignes.append(f"- {s['fichier']} : « {s.get('titre')} », {s.get('auteur')}, {lic}, {s.get('page')}")
    with open(f"{SFX}/CREDITS.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action", required=True)
    a = sub.add_parser("analyser"); a.add_argument("depot"); a.add_argument("--planches", default=None)
    r = sub.add_parser("ranger"); r.add_argument("depot"); r.add_argument("role"); r.add_argument("numero", type=int)
    r.add_argument("--debut", type=float); r.add_argument("--fin", type=float); r.add_argument("--nom")
    r.add_argument("--impact", type=float, help="l'instant qui compte dans le fichier rangé, quand ce n'est pas le pic mesuré")
    r.add_argument("--avec", type=int, help="second candidat du même rôle glissé dessous, impacts alignés")
    r.add_argument("--avec-gain", type=float, default=-6.0, help="niveau du second candidat, en dB (défaut -6)")
    sub.add_parser("credits")
    p = ap.parse_args()
    if p.action == "analyser":
        analyser(p.depot, p.planches)
    elif p.action == "ranger":
        ranger(p.depot, p.role, p.numero, p.debut, p.fin, p.nom, p.avec, p.avec_gain, p.impact)
    else:
        credits()


if __name__ == "__main__":
    sys.exit(main())
