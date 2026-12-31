#!/usr/bin/env python3
"""Oreilles du kit de montage : earshot (github.com/Leonxlnx/earshot, licence MIT) écoute les sons qu'une session ne peut
pas entendre, et fabrique des bruitages en code.

  python3 oreilles.py installer [--sans-ecoute]   earshot à la version épinglée (earshot.json), puis l'écoute : torch CPU
                                                   et les deux modèles, téléchargés depuis Hugging Face et PyTorch, ou
                                                   pris dans la version oreilles-earshot du dépôt OREILLES_DEPOT
  python3 oreilles.py etat                         ce qui est en place
  python3 oreilles.py fabriquer ROLE "description en anglais" [--prises 3] [--dossier fabriques]
                                                   des prises d'un son, rangées comme des candidats Openverse :
                                                   sons.py analyser puis sons.py ranger s'en servent tels quels
  python3 oreilles.py classer DOSSIER "description en anglais" [--top 5]
                                                   classe des sons à l'écoute (un rôle de depot-sons, par exemple)
  python3 oreilles.py ecouter FICHIER [--debut S] [--fin S]   ce qu'earshot entend dans un son ou une vidéo
  python3 oreilles.py synchro VIDEO [--journal J] [--repere T:FICHIER[:ANCRE[:FIN]]] [--tolerance 0.04] [--sans-ecoute]
                                                   chaque bruitage à moins de 40 ms de l'image, sinon code 1 ; signale
                                                   aussi un bruitage qui dure sous une voix
  python3 oreilles.py earshot ARGUMENTS...         earshot lui-même, avec les réglages du kit

Le journal des bruitages. kit/build.py, serie/build_serie.py, serie/mixage.py, hyperframes/poser.py et
hyperframes/episode.py écrivent à côté de la vidéo qu'ils produisent un fichier NOM.bruitages.json : un repère par son
posé, {"t": instant de l'image où doit tomber l'ancre du son, "fichier", "dossier", "ancre": instant de l'ancre dans
l'extrait (l'impact d'un boom, d'un pop, d'un tampon ou d'un toc ; 0 pour un son posé par son début), "debut" et "fin":
l'extrait du fichier, "role", "gain", "etape"}. Une étape qui part d'une vidéo déjà pourvue d'un journal le reprend.

synchro retrouve chaque son dans la vidéo finie par corrélation avec son fichier, à la milliseconde près, même sous la
voix ou la musique. Il donne l'écart à l'image, la netteté de la corrélation (sous 0,15 : son introuvable, couvert ou
absent) et l'émergence du son sur le reste du mélange. Avec l'écoute installée, earshot timeline dit en plus s'il entend
le son comme un événement, et à combien de dB au-dessus du fond. Un bruitage qui passe plus de 0,6 s sous une voix, à moins
de 14 dB d'elle, est signalé à part : l'oreille n'entend plus un effet, elle entend un bruit derrière la personne. Le
raccourcir ou le baisser, sauf s'il est voulu (un jingle, une foule). Le contrôle compare au plan : un repère juste dans le
plan et faux à l'image (un instant mal mesuré sur le calque) ne se voit qu'en regardant l'image.
Besoin : ffmpeg, numpy, scipy (installé avec earshot), gh pour installer l'écoute."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
EPINGLE = os.path.join(ICI, "earshot.json")
DEPOT = os.environ.get("OREILLES_DEPOT")   # propriétaire/dépôt dont une version GitHub porte les modèles ; sans lui,
                                           # téléchargement direct (Hugging Face, index CPU de PyTorch)
ACCUEIL = os.path.abspath(os.path.expanduser(os.environ.get("EARSHOT_HOME") or "~/.cache/earshot"))
TELECHARGES = os.path.abspath(os.path.expanduser(os.environ.get("OREILLES_TELECHARGES") or "~/models/oreilles"))
SR = 48000
TOLERANCE = 0.040          # 40 ms : un peu plus d'une image à 30 i/s
CORRELATION_MIN = 0.15     # en dessous, le son n'est pas retrouvé dans la vidéo
IMPACTS = ("boom", "pop", "tampon", "toc", "verre", "clic", "obturateur", "feutre", "interrupteur", "ping", "rebond", "tic")   # sons qui doivent frapper sur l'instant : leur impact, pas leur début
os.environ.setdefault("EARSHOT_HOME", ACCUEIL)


# ------------------------------------------------------------------ installation
def epingle():
    return json.load(open(EPINGLE, encoding="utf-8"))


def env_earshot():
    e = dict(os.environ)
    e["EARSHOT_HOME"] = ACCUEIL
    e.setdefault("EARSHOT_OFFLINE", "1")   # jamais de téléchargement en douce : c'est le rôle d'installer
    e.setdefault("EARSHOT_THREADS", str(max(1, os.cpu_count() or 1)))
    return e


def earshot(args, capture=False, env=None):
    """lance earshot (le module du Python courant, sans dépendre du PATH)"""
    return subprocess.run([sys.executable, "-m", "earshot"] + list(args), env=env or env_earshot(),
                          capture_output=capture, text=True)


def pip(*args):
    base = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    r = subprocess.run(base + ["--break-system-packages"] + list(args), capture_output=True, text=True)
    if r.returncode and "no such option" in (r.stderr or ""):
        r = subprocess.run(base + list(args), capture_output=True, text=True)
    if r.returncode:
        print((r.stderr or r.stdout).strip()[-1500:])
    return r.returncode == 0


def module_ok(*noms):
    code = "import " + ", ".join(noms)
    return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def version_module(nom):
    r = subprocess.run([sys.executable, "-c", f"import {nom}; print({nom}.__version__)"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def earshot_en_place():
    """(version, commit) d'earshot installé, ou (None, None)"""
    try:
        from importlib import metadata
        d = metadata.distribution("earshot")
    except Exception:  # noqa: BLE001
        return None, None
    commit = None
    try:
        commit = (json.loads(d.read_text("direct_url.json") or "{}").get("vcs_info") or {}).get("commit_id")
    except Exception:  # noqa: BLE001
        pass
    return d.version, commit


def empreinte(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


_FICHIERS = {}


def gh_telecharger(tag, nom):
    """télécharge un fichier d'une version du dépôt dans TELECHARGES. Par l'API REST : une session de Claude n'a pas
    l'API GraphQL de GitHub, dont se sert gh release download."""
    try:
        os.makedirs(TELECHARGES, exist_ok=True)
        if tag not in _FICHIERS:
            r = subprocess.run(["gh", "api", f"repos/{DEPOT}/releases/tags/{tag}"], capture_output=True, text=True)
            if r.returncode:
                return False, (r.stderr or r.stdout).strip()
            _FICHIERS[tag] = {a["name"]: a["id"] for a in json.loads(r.stdout).get("assets", [])}
        if nom not in _FICHIERS[tag]:
            return False, f"{nom} absent de la version {tag}"
        with open(os.path.join(TELECHARGES, nom), "wb") as f:
            r = subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"repos/{DEPOT}/releases/assets/{_FICHIERS[tag][nom]}"], stdout=f, stderr=subprocess.PIPE, text=True)
    except OSError as e:                               # gh n'est pas sur la machine, ou le fichier ne s'écrit pas
        return False, f"gh introuvable, ou fichier impossible à écrire ({e})"
    return r.returncode == 0, (r.stderr or "").strip()


def manifeste_attendu(version):
    """L'empreinte que le dépôt attend pour le manifeste de cette version (modeles-empreintes.json, à côté d'earshot.json), ou None si
    elle manque ou ne se lit pas. Le manifeste rangé dans la version repère un fichier abîmé ; seule cette empreinte, gardée
    ailleurs, repère une version remplacée. Elle se lit avec ou sans « sha256: » devant (c'est ainsi que GitHub la donne), en
    majuscules, avec des espaces autour, dans un fichier enregistré par un éditeur qui y met sa marque de début."""
    try:
        v = json.load(open(os.path.join(ICI, "modeles-empreintes.json"), encoding="utf-8-sig"))[version]["manifeste_sha256"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):   # RecursionError : un fichier aux crochets emboîtés sans fin
        return None
    v = v.strip().lower() if isinstance(v, str) else ""
    if v.startswith("sha256:"):
        v = v[7:]
    return v if len(v) == 64 and all(c in "0123456789abcdef" for c in v) else None


def verifier_manifeste(chemin, version):
    """Arrête tout si le manifeste téléchargé n'est pas celui que le dépôt attend, ou si le dépôt n'en attend aucun : sans
    empreinte lisible, une version remplacée passerait sans rien dire."""
    attendu = manifeste_attendu(version)
    if not attendu:
        sys.exit(f"pas d'empreinte lisible pour la version {version} dans modeles-empreintes.json : rien n'est installé "
                 "(la relever, voir la note de ce fichier).")
    if empreinte(chemin) != attendu:
        sys.exit(f"le manifeste de la version {version} n'est pas celui qu'attend modeles-empreintes.json : la version a été "
                 "refaite (relever sa nouvelle empreinte, voir la note de ce fichier) ou remplacée. Rien n'est installé.")


def manifeste(p):
    if not DEPOT:   # pas de dépôt qui porte les modèles : téléchargement direct (Hugging Face, index CPU de PyTorch)
        return None
    ok, msg = gh_telecharger(p["release"], "manifeste.json")
    if not ok:
        print(f"version {p['release']} du dépôt {DEPOT} illisible ({msg[:200]}) : vérifier OREILLES_DEPOT")
        return None
    verifier_manifeste(os.path.join(TELECHARGES, "manifeste.json"), p["release"])
    man = json.load(open(os.path.join(TELECHARGES, "manifeste.json"), encoding="utf-8"))
    if man.get("earshot", {}).get("commit") != p["earshot"]["commit"]:
        print("la version oreilles-earshot a été faite pour un autre earshot que celui d'earshot.json : "
              "la refaire avec les versions de earshot.json")
    return man


def installer_torch(p, man):
    py = f"{sys.version_info.major}.{sys.version_info.minor}"
    roue = next((r for r in (man or {}).get("torch", []) if r["python"] == py), None)
    if roue:
        ok, msg = gh_telecharger(p["release"], roue["envoi"])
        src, dst = os.path.join(TELECHARGES, roue["envoi"]), os.path.join(TELECHARGES, roue["fichier"])
        if not ok or empreinte(src) != roue["sha256"]:
            print(f"roue de torch pour Python {py} mal téléchargée : {msg[:200]}")
            return False
        os.replace(src, dst)
        ok = pip(dst)
        os.remove(dst)
        return ok and module_ok("torch")
    # ailleurs que dans l'espace de travail de Claude : l'index CPU de PyTorch répond
    v = p["torch"].get("version")
    print(f"pas de roue de torch pour Python {py} dans la version {p['release']} : essai sur l'index CPU de PyTorch")
    return pip("torch" + (f"=={v}" if v else ""), "--index-url", "https://download.pytorch.org/whl/cpu") and module_ok("torch")


def etats_modeles():
    code = ("import json; from earshot import config; from earshot.models import hub; "
            "print(json.dumps({m: hub.resolve(m).state for m in (config.CLAP_MODEL, config.AST_MODEL)}))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env_earshot())
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def modeles_ok():
    e = etats_modeles()
    return bool(e) and all(v == "cached" for v in e.values())


def extraire(tar, dest):
    os.makedirs(dest, exist_ok=True)
    try:
        with tarfile.open(tar, "r:") as t:            # un tar simple : jamais une archive compressée cachée dedans
            if hasattr(tarfile, "data_filter"):
                t.extractall(dest, filter="data")      # refuse tout chemin ou lien qui sortirait de dest
            else:
                racine = os.path.realpath(dest)
                for m in t.getmembers():
                    cible = os.path.realpath(os.path.join(dest, m.name))
                    if not cible.startswith(racine + os.sep):
                        sys.exit(f"archive suspecte : {m.name}")
                t.extractall(dest)
    except tarfile.TarError as e:                      # une archive compressée, abîmée, ou dont un chemin sort du dossier
        sys.exit(f"archive refusée ({os.path.basename(tar)}) : {e}")


def installer_modeles(p, man):
    if man and man.get("modeles"):
        m = man["modeles"]
        print(f"modèles d'écoute : {m['octets'] / 1e9:.1f} Go à télécharger")
        ok, msg = gh_telecharger(p["release"], m["fichier"])
        tar = os.path.join(TELECHARGES, m["fichier"])
        if not ok or empreinte(tar) != m["sha256"]:
            print(f"modèles mal téléchargés : {msg[:200]}")
            return False
        extraire(tar, ACCUEIL)
        os.remove(tar)
    else:
        env = env_earshot()
        env.pop("EARSHOT_OFFLINE", None)
        earshot(["doctor", "--fetch"], env=env)   # là où Hugging Face répond
    return modeles_ok()


def installer(sans_ecoute=False):
    p = epingle()
    version, commit = p["earshot"]["version"], p["earshot"]["commit"]
    ecoute = not sans_ecoute
    man = manifeste(p) if ecoute and not (module_ok("torch") and modeles_ok()) else None
    # torch d'abord : sinon pip irait chercher sur PyPI le torch à CUDA (plusieurs Go)
    if ecoute and not module_ok("torch") and not installer_torch(p, man):
        print("écoute indisponible : torch ne s'installe pas ; earshot fabriquera les sons sans les écouter")
        ecoute = False
    extras = "listen,measure,images" if ecoute else "measure,images"
    v, c = earshot_en_place()
    if (v, c) != (version, commit) or not module_ok("librosa", "matplotlib") or (ecoute and not module_ok("transformers")):
        args = [f"earshot[{extras}] @ git+https://github.com/{p['earshot']['depot']}@{commit}"]
        tv = version_module("torch")
        if tv:   # garder le torch CPU en place
            contraintes = os.path.join(tempfile.mkdtemp(), "contraintes.txt")
            open(contraintes, "w").write(f"torch=={tv}\n")
            args += ["-c", contraintes]
        if not pip(*args):
            sys.exit("earshot ne s'installe pas")
    if ecoute and not modeles_ok() and not installer_modeles(p, man):
        print("écoute indisponible : modèles absents ; earshot fabriquera les sons sans les écouter")
        ecoute = False
    v, c = earshot_en_place()
    print(f"earshot {v} ({(c or '?')[:7]})" + ("" if (v, c) == (version, commit) else f", attendu {version} ({commit[:7]})"))
    if ecoute:
        r = earshot(["doctor", "--load"], capture=True)
        lignes = [ln for ln in (r.stdout or "").splitlines() if ln.split(":")[0].strip() in
                  ("clap_load_s", "clap_one_window_s", "ast_load_s", "ast_one_window_s", "error", "errors")]
        print("\n".join(lignes) if lignes else (r.stdout or r.stderr or "").strip()[-600:])
        print(f"écoute prête : torch {version_module('torch')}, transformers {version_module('transformers')}, modèles dans {ACCUEIL}")
    return 0


def etat():
    p = epingle()
    v, c = earshot_en_place()
    print(f"earshot en place : {v or 'non'} ({(c or '-')[:7]}) ; épinglé : {p['earshot']['version']} ({p['earshot']['commit'][:7]})")
    print(f"torch : {version_module('torch') or 'non'} ; transformers : {version_module('transformers') or 'non'}")
    for m, s in etats_modeles().items():
        print(f"modèle {m} : {s}")
    print(f"modèles et caches dans {ACCUEIL}")
    return 0


# ------------------------------------------------------------------ fabriquer, classer, écouter
def fabriquer(role, description, prises=3, dossier="fabriques"):
    os.makedirs(os.path.join(dossier, role), exist_ok=True)
    chemin = os.path.join(dossier, "candidats.json")
    cat = json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else {
        "note": "Sons fabriqués par earshot (oreilles.py fabriquer), rangés comme des candidats Openverse : "
                "sons.py analyser et sons.py ranger s'en servent tels quels.", "candidats": []}
    deja = [int(c["fichier"].split("/")[1][:2]) for c in cat["candidats"] if c["role"] == role]
    num0 = max(deja, default=0) + 1
    for k in range(prises):
        num = num0 + k
        rel = f"{role}/{num:02d}-earshot.wav"
        r = earshot(["make", description, "-o", os.path.join(dossier, rel), "--seed", str(num), "--json"], capture=True)
        if r.returncode:
            sys.exit((r.stderr or r.stdout).strip()[-800:])
        d = json.loads(r.stdout)
        son = d.get("sound") or "?"
        cat["candidats"].append({"role": role, "fichier": rel, "titre": f"{son} (earshot, prise {num})",
                                 "auteur": "earshot (Leon Lin), son rendu dans le kit",
                                 "licence": "libre (son rendu par earshot, code MIT)",
                                 "page": "https://github.com/Leonxlnx/earshot", "id": f"earshot:{son}:{num}"})
        print(f"{rel} : {son}" + (f"  (aussi : {', '.join(d.get('also') or [])})" if k == 0 and d.get("also") else ""))
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(cat, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"ensuite : python3 {ICI}/sons.py analyser {dossier} --planches planches ; "
          f"python3 {ICI}/oreilles.py classer {os.path.join(dossier, role)} \"{description}\" ; "
          f"python3 {ICI}/sons.py ranger {dossier} {role} NUMERO")
    return 0


def classer(dossier, description, top=5):
    r = earshot(["rank", description, dossier, "--top", str(top), "--json"], capture=True)
    if r.returncode:
        sys.exit((r.stderr or r.stdout).strip()[-800:])
    d = json.loads(r.stdout)
    rangs = d.get("results") or []
    if not rangs:
        print(json.dumps(d, ensure_ascii=False, indent=1)[:3000])
        return 0
    # z : écart du son à la description, en écarts types d'un vocabulaire de référence ; verdict d'earshot (strong,
    # good, weak, poor...) ; sounds_most_like : ce à quoi le son ressemble le plus dans ce vocabulaire
    verdicts = {"strong": "net", "good": "bon", "plausible": "plausible", "weak": "faible", "no match": "aucun rapport"}
    print(f"« {description} » : {len(rangs)} sons classés à l'écoute (CLAP), du plus proche au plus lointain")
    for k, it in enumerate(rangs, 1):
        nom = os.path.relpath(it.get("path") or "?", dossier)
        z = it.get("z")
        v = verdicts.get(it.get("verdict"), it.get("verdict") or "?")
        print(f"{k:2d}. {nom:34.34}  z {z:+5.2f}  {v:13.13}" if isinstance(z, (int, float)) else f"{k:2d}. {nom}",
              f" ressemble surtout à : {it.get('sounds_most_like') or '?'}" + ("  (presque muet)" if it.get("near_silent") else ""))
    return 0


def ecouter(fichier, debut=None, fin=None):
    args = ["describe", fichier, "--top", "5"]
    if debut is not None:
        args += ["--start", str(debut)]
    if fin is not None:
        args += ["--end", str(fin)]
    return earshot(args).returncode


# ------------------------------------------------------------------ synchro
def lire_audio(chemin):
    """(mono, crêtes) : la moyenne des voies, pour retrouver les sons, et le maximum des voies, pour la saturation.
    Le mélange en mono de ffmpeg (-ac 1) additionne les voies à 0,707 et dépasse 1 sans que rien ne sature."""
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", chemin, "-map", "0:a:0", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.float32).reshape(-1, 2).astype(np.float64)
    return x.mean(axis=1), np.abs(x).max(axis=1)


def lire_mono(chemin):
    return lire_audio(chemin)[0]


def debuts(video):
    """(début de l'image, début du son) dans le fichier, en secondes"""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time", "-of", "json", video],
                       capture_output=True, text=True, check=True)
    flux = json.loads(r.stdout).get("streams", [])
    def debut(genre):
        s = next((s for s in flux if s.get("codec_type") == genre), None)
        try:
            return float(s.get("start_time")) if s else 0.0
        except (TypeError, ValueError):
            return 0.0
    return debut("video"), debut("audio")


def trouver(fichier, dossier=None):
    if not fichier:
        return None
    if os.path.isabs(fichier) and os.path.exists(fichier):
        return fichier
    for d in (dossier, os.environ.get("SFX_DIR"), os.environ.get("SFX"), os.path.expanduser("~/sfx"),
              os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, os.path.basename(fichier))):
            return os.path.join(d, os.path.basename(fichier))
    return None


def charger_journal(video, journal=None, reperes_main=()):
    chemin = journal or os.path.splitext(video)[0] + ".bruitages.json"
    reps = []
    if os.path.exists(chemin):
        d = json.load(open(chemin, encoding="utf-8"))
        reps = list(d.get("reperes", []) if isinstance(d, dict) else d)
    elif journal:
        sys.exit(f"journal introuvable : {journal}")
    for txt in reperes_main:   # T:FICHIER[:ANCRE[:FIN]]
        morceaux = txt.split(":")
        reps.append({"t": float(morceaux[0]), "fichier": morceaux[1], "ancre": float(morceaux[2]) if len(morceaux) > 2 else 0.0,
                     "fin": float(morceaux[3]) if len(morceaux) > 3 else None, "etape": "à la main"})
    return sorted(reps, key=lambda r: r["t"]), chemin


def correler(seg, gabarit):
    """corrélation normalisée de gabarit le long de seg (mode valid), de -1 à 1"""
    n = len(gabarit)
    try:
        from scipy.signal import fftconvolve
        num = fftconvolve(seg, gabarit[::-1], mode="valid")
    except ImportError:   # sans scipy (earshot pas installé) : la même chose avec numpy
        taille = 1 << int(np.ceil(np.log2(len(seg) + n)))
        num = np.fft.irfft(np.fft.rfft(seg, taille) * np.fft.rfft(gabarit[::-1], taille), taille)[n - 1:len(seg)]
    c = np.concatenate([[0.0], np.cumsum(seg ** 2)])
    e = c[n:] - c[:-n]
    rien = max(1e-12, 1e-6 * float(e.max(initial=0.0)))      # un silence complet ne ressemble à rien (la division y donnait 71 pour un maximum de 1)
    return np.where(e > rien, num / (np.sqrt(np.maximum(e, rien)) * (np.linalg.norm(gabarit) + 1e-20)), 0.0)


def mesurer(y, cretes, delta, rep, son, rayon, tolerance=TOLERANCE):
    """retrouve le son du repère dans y (son de la vidéo, mono) ; delta : début du son moins début de l'image.
    Deux lectures de la corrélation : la meilleure correspondance dans tout le rayon (globale) et la meilleure à moins de
    la tolérance de l'instant prévu (locale). synchro tranche avec les deux."""
    ancre, deb, fin = float(rep.get("ancre") or 0.0), float(rep.get("debut") or 0.0), rep.get("fin")
    s = son[int(round(deb * SR)): int(round(float(fin) * SR)) if fin else None]
    i_a = int(round(ancre * SR))
    g0, g1 = max(0, i_a - int(0.05 * SR)), min(len(s), i_a + int(0.35 * SR))
    gab = s[g0:g1]
    if len(gab) < int(0.02 * SR) or np.sqrt(np.mean(gab ** 2)) < 1e-5:
        return {"etat": "son vide"}
    t0 = float(rep["t"]) - (i_a - g0) / SR                      # début attendu du gabarit, en temps de l'image
    j0 = int(round((t0 - rayon - delta) * SR))
    j1 = int(round((t0 + rayon - delta) * SR)) + len(gab)
    seg = np.concatenate([np.zeros(max(0, -j0)), y[max(0, j0):max(0, min(len(y), j1))], np.zeros(max(0, j1 - len(y)))])
    if len(seg) < len(gab) or j0 >= len(y):
        return {"etat": "hors de la vidéo"}
    ncc = correler(seg, gab)
    k_glob = int(np.argmax(ncc))
    k0, w_tol = int(round(rayon * SR)), int(round(tolerance * SR))   # k0 : le gabarit tombe pile à l'instant prévu
    a, b = max(0, k0 - w_tol), min(len(ncc), k0 + w_tol + 1)
    k_loc = a + int(np.argmax(ncc[a:b]))
    def emergence(k):
        w = seg[k:k + len(gab)]
        alpha = float(w @ gab / (gab @ gab))
        reste = w - alpha * gab
        return 10 * np.log10((alpha ** 2 * float(gab @ gab) + 1e-20) / (float(reste @ reste) + 1e-20))
    ecart = lambda k: (j0 + k) / SR + delta - t0
    i_t = int(round((float(rep["t"]) - delta) * SR))
    crete = float(cretes[max(0, i_t - int(0.05 * SR)): max(0, i_t + int(0.5 * SR))].max(initial=0.0))
    # impact de l'extrait (pic de l'enveloppe, comme sons.py) par rapport à son ancre : un son qui frappe, posé par
    # son début, s'entend en retard de tout ce qui précède son coup (le toc du 30/11/2026 : quatre images)
    h, n = int(0.0025 * SR), int(0.005 * SR)
    c = np.concatenate([[0.0], np.cumsum(s ** 2)])
    idx = np.arange(0, max(1, len(s) - n), h)
    impact = float(np.argmax(c[np.minimum(idx + n, len(s))] - c[idx])) * h / SR
    # retenu : l'endroit prévu dès que le son y est net (corrélation d'au moins CORRELATION_MIN et de la moitié de la
    # meilleure du rayon : un même son posé ou déjà présent tout près ne le détourne pas) ; sinon la meilleure du rayon
    k = k_loc if ncc[k_loc] >= max(CORRELATION_MIN, 0.5 * ncc[k_glob]) else k_glob
    return {"ecart_ms": round(ecart(k) * 1000, 1), "correlation": round(float(ncc[k]), 2),
            "correlation_max": round(float(ncc[k_glob]), 2), "ecart_max_ms": round(ecart(k_glob) * 1000, 1),
            "emergence_db": round(float(emergence(k)), 1), "crete": round(crete, 3),
            "impact_ms": round((impact - ancre) * 1000, 1)}


def sous_la_voix(y, delta, rep, son, ecart_ms=0.0, marge=14.0, mini=0.6):
    """(durée, début, fin, dB sous la voix) du plus long passage où le son dure sous une voix, sinon None. Le son est retiré du
    mélange au niveau où il s'y trouve ; ce qui reste, là où quelqu'un parle, est comparé à lui toutes les 50 ms."""
    ancre, deb, fin = float(rep.get("ancre") or 0.0), float(rep.get("debut") or 0.0), rep.get("fin")
    s = son[int(round(deb * SR)): int(round(float(fin) * SR)) if fin else None]
    j = int(round((float(rep["t"]) - ancre + ecart_ms / 1000 - delta) * SR))
    s = s[max(0, -j):]; j = max(0, j); s = s[:max(0, len(y) - j)]
    p = SR // 20
    if len(s) < mini * SR:
        return None
    # au point près : l'écart est arrondi au dixième de milliseconde, et deux points de travers empêchent de retirer un son aigu
    va = [k for k in range(-6, 7) if 0 <= j + k and j + k + len(s) <= len(y)]
    j += max(va, key=lambda k: float(y[j + k: j + k + len(s)] @ s), default=0)
    m, n = 10 * p, len(s) // p                                          # une demi-seconde de mélange de chaque côté, pour juger la voix au bord du son
    x = np.concatenate([np.zeros(max(0, m - j)), y[max(0, j - m): j + n * p + m]]); x = np.concatenate([x, np.zeros((n + 20) * p - len(x))])
    x[m:m + n * p] -= float(x[m:m + n * p] @ s[:n * p]) / float(s[:n * p] @ s[:n * p] + 1e-20) * s[:n * p]
    a = float(y[j:j + n * p] @ s[:n * p]) / float(s[:n * p] @ s[:n * p] + 1e-20)
    puissance = lambda z: (z[:len(z) // p * p].reshape(-1, p) ** 2).mean(1) + 1e-12
    reste, bruit, tout = puissance(x), puissance(a * s[:n * p]), 10 * np.log10(puissance(y))
    seuil = max(-45.0, np.percentile(tout[tout > -60], 60) - 14) if (tout > -60).any() else 0      # plus bas, ce n'est pas une voix
    quelqu_un = 10 * np.log10(reste) > seuil
    autour = np.array([bruit[max(0, i - 3): i + 4].max() for i in range(n)])
    quelqu_un[10:10 + n] &= reste[10:10 + n] > 0.25 * autour             # moins : la trace que l'encodage laisse du bruit, personne ne parle
    parle = np.convolve(quelqu_un, np.ones(9), "same")[10:10 + n] > 0
    voix = np.convolve(reste, np.ones(21) / 21, "same")[10:10 + n]       # la voix, moyennée sur une seconde
    sous = parle & (10 * np.log10(bruit) > 10 * np.log10(voix) - marge)
    pire, i = None, 0
    while i < n:
        k = i
        while k < n and sous[k:k + 3].any():                             # un creux de 0,1 s ne coupe pas le passage
            k += 1
        if (k - i) * 0.05 > mini and (pire is None or k - i > pire[1] - pire[0]):
            pire = (i, k)
        i = max(k, i + 1)
    if pire is None:
        return None
    i, k = pire
    return ((k - i) * 0.05, j / SR + delta + i * 0.05, j / SR + delta + k * 0.05,
            float(10 * np.log10(voix[i:k].mean() / bruit[i:k].mean())))


def ecoute_timeline(video, reps):
    """earshot timeline sur la vidéo, repères en guise de cues : {indice du repère: élément de sync}"""
    with tempfile.TemporaryDirectory() as tmp:
        cues = os.path.join(tmp, "cues.json")
        json.dump({"events": [{"t": float(r["t"]), "kind": r.get("role") or "cue", "id": str(i)} for i, r in enumerate(reps)]},
                  open(cues, "w"))
        r = earshot(["timeline", video, "--cues", cues, "--detail", "low", "--json"], capture=True)
    if r.returncode:
        print("écoute earshot impossible :", (r.stderr or r.stdout).strip()[-300:])
        return {}
    try:
        items = (json.loads(r.stdout).get("sync", {}).get("cues") or {}).get("items", [])
    except ValueError:
        return {}
    out = {}
    for it in items:
        i = min(range(len(reps)), key=lambda j: abs(float(reps[j]["t"]) - it["t"]))
        if abs(float(reps[i]["t"]) - it["t"]) < 0.002:
            out[i] = it
    return out


def synchro(video, journal=None, reperes_main=(), tolerance=TOLERANCE, sans_ecoute=False, rapport=None):
    reps, chemin = charger_journal(video, journal, reperes_main)
    if not reps:
        print(f"aucun repère : pas de journal des bruitages ({chemin}) ; le passer avec --journal, ou des repères avec "
              "--repere T:FICHIER[:ANCRE[:FIN]]")
        return 2
    y, cretes = lire_audio(video)
    dv, da = debuts(video)
    delta = da - dv
    sons, lignes, a_corriger = {}, [], []
    for i, rep in enumerate(reps):
        f = trouver(rep.get("fichier"), rep.get("dossier"))
        ligne = {"t": round(float(rep["t"]), 3), "role": rep.get("role"), "fichier": os.path.basename(rep.get("fichier") or ""),
                 "etape": rep.get("etape")}
        if not f:
            ligne["etat"] = "synthèse, pas de fichier de référence" if rep.get("synthese") else "fichier du son introuvable"
            lignes.append(ligne)
            continue
        if f not in sons:
            sons[f] = lire_mono(f)
        # rayon de recherche : 250 ms, moins quand le même son revient tout près (ne pas le confondre avec son voisin)
        voisins = [abs(float(r["t"]) - float(rep["t"])) for j, r in enumerate(reps)
                   if j != i and os.path.basename(r.get("fichier") or "") == ligne["fichier"]]
        rayon = min(0.25, max(0.06, 0.5 * min(voisins, default=1.0)))
        ligne.update(mesurer(y, cretes, delta, rep, sons[f], rayon, tolerance))
        if "ecart_ms" in ligne:
            if ligne["correlation"] < CORRELATION_MIN:
                ligne["etat"] = "introuvable (couvert ou absent)"
            elif ligne["crete"] > 1.0:     # au-delà de 0 dBFS une fois décodé : écrêté à la lecture
                ligne["etat"] = "saturé"
            elif abs(ligne["ecart_ms"]) > tolerance * 1000:
                ligne["etat"] = "en retard" if ligne["ecart_ms"] > 0 else "en avance"
            elif (rep.get("role") or "") in IMPACTS and abs(ligne["impact_ms"] + ligne["ecart_ms"]) > tolerance * 1000:
                ligne["etat"] = "impact décalé"
            else:
                ligne["etat"] = "calé"
            if ligne["correlation"] >= CORRELATION_MIN:
                ligne["sous_la_voix"] = sous_la_voix(y, delta, rep, sons[f], ligne["ecart_ms"])
        lignes.append(ligne)
    if not sans_ecoute and module_ok("torch", "transformers") and modeles_ok():
        for i, it in ecoute_timeline(video, reps).items():
            lignes[i]["earshot"] = {k: it.get(k) for k in ("status", "offset_ms", "event_prominence_db", "event")}
    print(f"Synchro des bruitages : {os.path.basename(video)}, {len(reps)} repères ({os.path.basename(chemin)}), "
          f"tolérance {tolerance * 1000:.0f} ms")
    for ln in lignes:
        txt = f"  {ln['t']:8.3f} s  {str(ln.get('role') or '-'):9.9} {ln['fichier']:18.18}"
        if "ecart_ms" in ln:
            txt += f"  écart {ln['ecart_ms']:+6.1f} ms  corrélation {ln['correlation']:.2f}  émergence {ln['emergence_db']:+5.1f} dB"
            if ln.get("etat") == "impact décalé":
                txt += f"  impact à {ln['impact_ms'] + ln['ecart_ms']:+.0f} ms"
        e = ln.get("earshot")
        if e:
            prom = e.get("event_prominence_db")
            txt += f"  earshot {e.get('status')}" + (f" {prom:+.0f} dB" if isinstance(prom, (int, float)) else "")
        txt += f"  {ln.get('etat', '?')}"
        print(txt)
        if ln.get("etat") not in ("calé", "synthèse, pas de fichier de référence"):
            a_corriger.append(ln)
    ecarts = [ln["ecart_ms"] for ln in lignes if ln.get("etat") in ("calé", "en retard", "en avance")]
    if len(ecarts) >= 3 and abs(float(np.median(ecarts))) > 10:
        print(f"Décalage commun : {np.median(ecarts):+.0f} ms en médiane : tout le son est décalé par rapport à l'image "
              "(un montage ou un encodage qui a déplacé la piste), à corriger à l'étape qui l'a fait")
    calés = sum(ln.get("etat") == "calé" for ln in lignes)
    if a_corriger:
        def precision(ln):
            if ln.get("etat") in ("en retard", "en avance"):
                return f" de {abs(ln['ecart_ms']):.0f} ms"
            if ln.get("etat") == "impact décalé":
                return (f" (son posé par son début, son coup tombe {ln['impact_ms'] + ln['ecart_ms']:+.0f} ms après l'instant "
                        "prévu : le caler sur son impact)")
            return ""
        print(f"Résultat : {calés} calés, {len(a_corriger)} à corriger : " + " ; ".join(
            f"{ln['t']:.3f} s {ln.get('role') or ln['fichier']} : {ln.get('etat')}{precision(ln)}" for ln in a_corriger))
    else:
        print(f"Résultat : les {calés} bruitages sont calés à moins de {tolerance * 1000:.0f} ms de l'image.")
    for ln in lignes:
        if ln.get("sous_la_voix"):
            d, t0, t1, db = ln["sous_la_voix"]
            print(f"À écouter : {ln['fichier']} dure {d:.1f} s sous une voix, de {t0:.2f} à {t1:.2f} s, "
                  + (f"{db:.0f} dB sous elle" if db >= 0.5 else "aussi fort qu'elle")
                  + ". On l'entend comme un bruit derrière la personne : le raccourcir ou le baisser, sauf s'il est voulu.")
    if rapport:
        json.dump({"video": os.path.basename(video), "journal": os.path.basename(chemin), "tolerance_ms": tolerance * 1000,
                   "reperes": lignes}, open(rapport, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 1 if a_corriger else 0


# ------------------------------------------------------------------ ligne de commande
def main():
    if len(sys.argv) > 1 and sys.argv[1] == "earshot":
        return earshot(sys.argv[2:]).returncode
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action", required=True)
    i = sub.add_parser("installer"); i.add_argument("--sans-ecoute", action="store_true")
    sub.add_parser("etat")
    f = sub.add_parser("fabriquer"); f.add_argument("role"); f.add_argument("description")
    f.add_argument("--prises", type=int, default=3); f.add_argument("--dossier", default="fabriques")
    c = sub.add_parser("classer"); c.add_argument("dossier"); c.add_argument("description"); c.add_argument("--top", type=int, default=5)
    e = sub.add_parser("ecouter"); e.add_argument("fichier"); e.add_argument("--debut", type=float); e.add_argument("--fin", type=float)
    s = sub.add_parser("synchro"); s.add_argument("video"); s.add_argument("--journal")
    s.add_argument("--repere", action="append", default=[], help="T:FICHIER[:ANCRE[:FIN]], repère sans journal (plusieurs possibles)")
    s.add_argument("--tolerance", type=float, default=TOLERANCE); s.add_argument("--sans-ecoute", action="store_true")
    s.add_argument("--rapport", help="écrit aussi le résultat en JSON")
    sub.add_parser("earshot", help="earshot lui-même : oreilles.py earshot ARGUMENTS...")
    a = ap.parse_args()
    if a.action == "installer":
        return installer(a.sans_ecoute)
    if a.action == "etat":
        return etat()
    if a.action == "fabriquer":
        return fabriquer(a.role, a.description, a.prises, a.dossier)
    if a.action == "classer":
        return classer(a.dossier, a.description, a.top)
    if a.action == "ecouter":
        return ecouter(a.fichier, a.debut, a.fin)
    return synchro(a.video, a.journal, a.repere, a.tolerance, a.sans_ecoute, a.rapport)


if __name__ == "__main__":
    sys.exit(main())
