"""Calage des mots avec WhisperX : alignement forcé (wav2vec2) du texte de la transcription sur le son, mot par mot.
Le texte ne change pas, seuls les temps des mots bougent : des sous-titres mot à mot qui tombent pile sur la voix.
Usage :
  python3 caler_mots.py installer                          une fois par session (environ 1 Go, deux à trois minutes)
  python3 caler_mots.py AUDIO MOTS.json SORTIE.json [--silences silences.json] [--montage timemap.json] [--langue fr]
AUDIO : le son de analyze.py (audio16k.wav) ; MOTS.json : words.json de transcribe.py (liste de {w, s, e}), relu ou non.
--montage : le timemap.json d'un épisode de la série ; chaque segment se cale à part, sans déborder sur le plan voisin. À
lancer après aligner.py, sur ep/words.json et ep/base16k.wav : WhisperX lit alors le texte relu, pas celui de la machine.
Sortie : SORTIE.json (mêmes mots, mêmes clés, temps recalés), SORTIE.txt (relecture, comme words.txt) et
SORTIE_rapport.json (décalage de chaque mot, score de l'alignement, mots posés dans un silence avant et après).
Un passage que WhisperX ne sait pas caler garde les temps de la transcription. WhisperX vit dans son propre environnement
Python (WHISPERX_VENV, ~/.venv-whisperx par défaut) : il demande une autre version de torch que les oreilles du kit."""
import hashlib, json, os, statistics, subprocess, sys, tarfile, tempfile, time

ICI = os.path.dirname(os.path.abspath(__file__))
DEPOT = os.environ.get("WHISPERX_DEPOT")   # propriétaire/dépôt dont une version GitHub porte roues et modèle ; sans lui,
                                           # téléchargement direct (Hugging Face, index CPU de PyTorch)
VENV = os.path.expanduser(os.environ.get("WHISPERX_VENV", "~/.venv-whisperx"))
MODELES = os.path.expanduser(os.environ.get("WHISPERX_MODELES", "~/models/whisperx"))
PY_VENV = os.path.join(VENV, "bin", "python")
PUNKT = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/tokenizers/punkt_tab.zip"
PUNKT_SHA256 = "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106"   # empreinte donnée par l'index de nltk_data
SR = 16000


def fiche():
    for c in (os.environ.get("WHISPERX_PIN"), os.path.join(ICI, "..", "outils", "whisperx.json")):
        if c and os.path.isfile(c):
            return c
    sys.exit("whisperx.json introuvable (outils/whisperx.json, à côté de kit/) : lancer le kit depuis le dépôt, ou donner WHISPERX_PIN")


def epingle():
    return json.load(open(fiche(), encoding="utf-8"))


def manifeste_attendu(version):
    """L'empreinte que le dépôt attend pour le manifeste de cette version (modeles-empreintes.json, à côté de whisperx.json), ou None si
    elle manque ou ne se lit pas. Le manifeste rangé dans la version repère un fichier abîmé ; seule cette empreinte, gardée
    ailleurs, repère une version remplacée. Elle se lit avec ou sans « sha256: » devant (c'est ainsi que GitHub la donne), en
    majuscules, avec des espaces autour, dans un fichier enregistré par un éditeur qui y met sa marque de début."""
    try:
        v = json.load(open(os.path.join(os.path.dirname(fiche()), "modeles-empreintes.json"), encoding="utf-8-sig"))[version]["manifeste_sha256"]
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


def empreinte(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for bloc in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


_FICHIERS = {}


def gh_telecharger(tag, nom, dest):
    """un fichier d'une version GitHub du dépôt, par l'API REST (une session de Claude n'a pas l'API GraphQL)"""
    try:
        if tag not in _FICHIERS:
            r = subprocess.run(["gh", "api", f"repos/{DEPOT}/releases/tags/{tag}"], capture_output=True, text=True)
            if r.returncode:
                return False, (r.stderr or r.stdout).strip()
            _FICHIERS[tag] = {a["name"]: a["id"] for a in json.loads(r.stdout).get("assets", [])}
        if nom not in _FICHIERS[tag]:
            return False, f"{nom} absent de la version {tag}"
        with open(dest, "wb") as f:
            r = subprocess.run(["gh", "api", "-H", "Accept: application/octet-stream",
                                f"repos/{DEPOT}/releases/assets/{_FICHIERS[tag][nom]}"], stdout=f, stderr=subprocess.PIPE, text=True)
    except OSError as e:                               # gh n'est pas sur la machine, ou le fichier ne s'écrit pas
        return False, f"gh introuvable, ou fichier impossible à écrire ({e})"
    return r.returncode == 0, (r.stderr or "").strip()


def venv_py(code):
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1") if modele_en_place(epingle()["modele"]["nom"]) else None
    r = subprocess.run([PY_VENV, "-c", code], capture_output=True, text=True, env=env)
    return r.returncode == 0, r.stdout.strip(), r.stderr.strip()


def pip(*args):
    return subprocess.run([PY_VENV, "-m", "pip", "install", "-q", "--disable-pip-version-check", *args]).returncode == 0


def extraire(tar, dest):
    try:
        with tarfile.open(tar, "r:") as tf:           # un tar simple : jamais une archive compressée cachée dedans
            if hasattr(tarfile, "data_filter"):
                tf.extractall(dest, filter="data")      # refuse tout chemin ou lien qui sortirait de dest
            else:
                racine = os.path.realpath(dest)
                for m in tf.getmembers():
                    if not os.path.realpath(os.path.join(dest, m.name)).startswith(racine + os.sep) and m.name not in (".", "./"):
                        sys.exit(f"archive suspecte : {m.name}")
                tf.extractall(dest)
    except tarfile.TarError as e:                      # une archive compressée, abîmée, ou dont un chemin sort du dossier
        sys.exit(f"archive refusée ({os.path.basename(tar)}) : {e}")


def modele_en_place(nom, revision=None):
    """un modèle de Hugging Face déjà dans le dossier des modèles (cache), à la révision donnée s'il y en a une"""
    if "/" not in nom:
        return False
    snap = os.path.join(MODELES, "models--" + nom.replace("/", "--"), "snapshots")
    return os.path.isdir(os.path.join(snap, revision)) if revision else os.path.isdir(snap) and bool(os.listdir(snap))


def installer():
    p = epingle()
    v_tor, v_aud, v_wx = p["torch"]["version"], p["torch"]["torchaudio"], p["whisperx"]["version"]
    if not os.path.exists(PY_VENV):
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    ok, pyv, _ = venv_py("import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')")
    os.makedirs(MODELES, exist_ok=True)
    tele = tempfile.mkdtemp(prefix="whisperx-")
    man = None
    if DEPOT:
        dest = os.path.join(tele, "manifeste.json")
        ok, msg = gh_telecharger(p["release"], "manifeste.json", dest)
        if not ok:
            sys.exit(f"version {p['release']} du dépôt {DEPOT} illisible ({msg[:200]}) : vérifier WHISPERX_DEPOT")
        verifier_manifeste(dest, p["release"])
        man = json.load(open(dest, encoding="utf-8"))
        if (man.get("whisperx"), man.get("torch"), man.get("torchaudio"), man["modele"]["nom"]) != \
                (v_wx, v_tor, v_aud, p["modele"]["nom"]):
            sys.exit(f"la version {p['release']} a été faite pour d'autres versions que celles de whisperx.json : "
                     "la refaire avec les versions de whisperx.json")
    # 1. torch et torchaudio CPU, d'abord : sinon pip irait chercher sur PyPI le torch à CUDA (plusieurs Go)
    ok, vers, _ = venv_py("import torch, torchaudio; print(torch.__version__.split('+')[0], torchaudio.__version__.split('+')[0])")
    if not ok or vers.split() != [v_tor, v_aud]:
        if man:
            roues = [r for r in man["roues"] if r["python"] == pyv]
            if len(roues) != 2:
                sys.exit(f"pas de roues de torch et torchaudio pour Python {pyv} dans la version {p['release']}")
            fichiers = []
            for r in roues:
                src, dst = os.path.join(tele, r["envoi"]), os.path.join(tele, r["fichier"])
                ok, msg = gh_telecharger(p["release"], r["envoi"], src)
                if not ok or empreinte(src) != r["sha256"]:
                    sys.exit(f"{r['envoi']} mal téléchargé : {msg[:200]}")
                os.replace(src, dst)
                fichiers.append(dst)
            if not pip("--no-deps", *fichiers):
                sys.exit("torch et torchaudio ne s'installent pas")
        elif not pip("--no-deps", f"torch=={v_tor}", f"torchaudio=={v_aud}", "--index-url", "https://download.pytorch.org/whl/cpu"):
            sys.exit("torch et torchaudio ne s'installent pas depuis l'index CPU de PyTorch")
    # 2. WhisperX sans ce qu'il demande (l'alignement n'a besoin ni de pyannote, ni de faster-whisper, ni de triton), et le reste :
    # transformers, pandas, nltk, numpy, et ce que torch demande. Versions exactes et empreintes (paquets-whisperx.txt, refait par
    # outils/verrou.py) : pip refuse tout fichier qui n'est pas dans la liste.
    verrou = os.path.join(ICI, "paquets-whisperx.txt")
    if not os.path.isfile(verrou):
        sys.exit("paquets-whisperx.txt manque à côté de caler_mots.py : copier tout le dossier kit, pas seulement ses scripts")
    if f"whisperx=={v_wx} " not in open(verrou, encoding="utf-8").read():
        sys.exit(f"paquets-whisperx.txt n'est pas fait pour WhisperX {v_wx} : relancer outils/verrou.py")
    if not pip("--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", verrou):
        sys.exit("WhisperX ne s'installe pas (paquets-whisperx.txt est fait pour les Python de outils/whisperx.json, ceux pour lesquels torch a ses roues)")
    # la découpe en phrases de WhisperX (nltk punkt_tab), prise directement dans le dépôt nltk_data sur GitHub : nltk
    # refuse de télécharger lui-même derrière un proxy (comme celui de l'espace de travail de Claude)
    ok, _, _ = venv_py("import nltk; nltk.data.find('tokenizers/punkt_tab/french/')")
    if not ok:
        zp = os.path.join(tele, "punkt_tab.zip")
        r = subprocess.run(["curl", "-sSfL", "-o", zp, PUNKT], capture_output=True, text=True)
        if not r.returncode and empreinte(zp) != PUNKT_SHA256:
            r = subprocess.CompletedProcess(r.args, 1, "", "punkt_tab.zip ne correspond pas à l'empreinte de l'index nltk_data")
        ok, _, err = venv_py(f"import zipfile, os, sys, nltk; d = os.path.join(sys.prefix, 'nltk_data', 'tokenizers'); "
                             f"os.makedirs(d, exist_ok=True); zipfile.ZipFile({zp!r}).extractall(d); "
                             "nltk.data.find('tokenizers/punkt_tab/french/')") if not r.returncode else (False, "", r.stderr)
        if not ok:
            print(f"découpe en phrases (nltk punkt_tab) absente : le calage risque d'échouer ({err[-200:]})")
    # 3. le modèle d'alignement, posé là où WhisperX le cherche (cache de Hugging Face, ou fichier au nom que torchaudio
    #    attend) : il ne le télécharge plus
    if man:
        m = man["modele"]
        hf = m.get("type") == "huggingface"
        cible = os.path.join(MODELES, m["fichier"]) if not hf else None
        pret = modele_en_place(m["nom"], m.get("revision")) if hf else \
            (os.path.exists(cible) and os.path.getsize(cible) == m["octets"])
        if not pret:
            print(f"modèle d'alignement : {m['octets'] / 1e6:.0f} Mo à télécharger")
            src = os.path.join(tele, m["envoi"])
            ok, msg = gh_telecharger(p["release"], m["envoi"], src)
            if not ok or empreinte(src) != m["sha256"]:
                sys.exit(f"modèle mal téléchargé : {msg[:200]}")
            if hf:
                extraire(src, MODELES)
                os.remove(src)
            else:
                os.replace(src, cible)
    ok, out, err = venv_py("import whisperx; m, meta = whisperx.load_align_model(language_code="
                           f"{p['modele']['langue']!r}, device='cpu', model_name={p['modele']['nom']!r}, model_dir={MODELES!r}, "
                           f"model_cache_only={modele_en_place(p['modele']['nom'])!r}); "
                           "print(meta['type'], len(meta['dictionary']))")
    if not ok:
        sys.exit(f"WhisperX installé mais le modèle ne se charge pas : {err[-400:]}")
    print(f"WhisperX {v_wx} prêt (torch {v_tor} CPU, modèle {p['modele']['nom']}, {out.split()[-1]} signes) : "
          f"{VENV}, modèles dans {MODELES}")


def decouper(mots, silences, duree, max_seg=30.0):
    """groupes de mots séparés par un silence (milieu des silences de 0,4 s et plus) ; un groupe trop long se coupe à
    son plus grand blanc entre deux mots. Renvoie (i0, i1, t1, t2) : mots[i0:i1], passage du son de t1 à t2."""
    bornes = sorted((a + b) / 2 for a, b in silences if b - a >= 0.4)
    if not bornes:
        bornes = [(mots[k]["e"] + mots[k + 1]["s"]) / 2 for k in range(len(mots) - 1) if mots[k + 1]["s"] - mots[k]["e"] >= 0.35]
    groupes, cur, j = [], [], 0
    for i, m in enumerate(mots):
        while j < len(bornes) and bornes[j] <= m["s"]:
            if cur:
                groupes.append(cur)
                cur = []
            j += 1
        cur.append(i)
    if cur:
        groupes.append(cur)

    def couper(g):
        if len(g) < 2 or mots[g[-1]]["e"] - mots[g[0]]["s"] <= max_seg:
            return [g]
        k = max(range(len(g) - 1), key=lambda k: mots[g[k + 1]]["s"] - mots[g[k]]["e"])
        return couper(g[:k + 1]) + couper(g[k + 1:])
    groupes = [h for g in groupes for h in couper(g)]
    segs = []
    for n, g in enumerate(groupes):
        prec = mots[groupes[n - 1][-1]]["e"] if n else 0.0
        suiv = mots[groupes[n + 1][0]]["s"] if n + 1 < len(groupes) else duree
        debut, fin = mots[g[0]]["s"], mots[g[-1]]["e"]
        t1 = max(0.0, (prec + debut) / 2 if n else debut - 0.5, debut - 1.0)
        t2 = min(duree, (fin + suiv) / 2 if n + 1 < len(groupes) else fin + 0.5, fin + 1.0)
        segs.append((g[0], g[-1] + 1, round(t1, 3), round(t2, 3)))
    return segs


UNITES = ("zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit "
          "dix-neuf").split()
DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante", 7: "soixante", 8: "quatre-vingt", 9: "quatre-vingt"}


def par_segment(mots, montage):
    """un passage par segment du montage (timemap.json de la série) : un mot ne se cale jamais sur la voix du plan voisin"""
    segs = []
    for s in json.load(open(montage, encoding="utf-8"))["segs"]:
        g = [i for i, m in enumerate(mots) if (m["seg"] == s["id"] if "seg" in m else s["out_a"] - 1e-3 <= m["s"] < s["out_b"] - 1e-3)]
        if g:
            segs.append((g[0], g[-1] + 1, round(s["out_a"], 3), round(s["out_b"], 3)))
    return segs


def en_lettres(n):
    """un nombre comme on le dit : 71 -> soixante-et-onze, 200 -> deux-cents, 1200 -> mille-deux-cents"""
    if n < 20:
        return UNITES[n]
    if n < 100:
        d, u = divmod(n, 10)
        if d in (7, 9):
            u += 10
        if u == 0:
            return DIZAINES[d] + ("s" if d == 8 else "")
        return DIZAINES[d] + ("-et-" if u in (1, 11) and d < 8 else "-") + UNITES[u]
    if n < 1000:
        c, r = divmod(n, 100)
        return ("" if c == 1 else UNITES[c] + "-") + "cent" + ("s" if c > 1 and not r else "") + ("-" + en_lettres(r) if r else "")
    if n < 1000000:
        m, r = divmod(n, 1000)
        return ("" if m == 1 else en_lettres(m).rstrip("s") + "-") + "mille" + ("-" + en_lettres(r) if r else "")
    return str(n)


def dit(mot):
    """le mot tel que WhisperX doit le lire, en un seul morceau : « bravo ! » (sortie de aligner.py) sans son espace, et les
    nombres en lettres (le modèle ne connaît pas les chiffres : un nombre se calait sur le mot suivant)"""
    import re
    return re.sub(r"\d+", lambda m: en_lettres(int(m.group())), "".join(mot.split()))


def cales_idx(scores):
    return [k for k, s in enumerate(scores) if s is not None]


def silences_du_son(audio):
    """silences du son, repérés comme analyze.py le fait (ffmpeg silencedetect), quand on n'en donne pas"""
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", audio, "-af", "silencedetect=noise=-32dB:d=0.3", "-f", "null", "-"],
                       capture_output=True, text=True)
    deb = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return [[max(0.0, a), b] for a, b in zip(deb, fin)]


def dans_un_silence(mots, silences):
    """mots dont plus de la moitié tombe dans un silence de 0,3 s ou plus : un mot posé là est presque toujours mal calé"""
    sil = [(a, b) for a, b in silences if b - a >= 0.3]
    n = 0
    for m in mots:
        d = max(m["e"] - m["s"], 1e-3)
        if any(min(b, m["e"]) - max(a, m["s"]) > d / 2 for a, b in sil):
            n += 1
    return n


def ecrire_txt(mots, chemin):
    lignes, cur, debut = [], [], 0.0
    for w in mots:
        if not cur:
            debut = w["s"]
        cur.append(w["w"])
        if len(cur) >= 10 or w["w"].endswith((".", "!", "?")):
            lignes.append(f"{debut:7.2f}  " + " ".join(cur))
            cur = []
    if cur:
        lignes.append(f"{debut:7.2f}  " + " ".join(cur))
    open(chemin, "w", encoding="utf-8").write("\n".join(lignes))


def caler(audio, entree, sortie, silences=None, langue=None, montage=None):
    import torch, whisperx
    torch.set_num_threads(max(1, os.cpu_count() or 2))
    p = epingle()
    langue = langue or p["modele"]["langue"]
    nom = p["modele"]["nom"] if langue == p["modele"]["langue"] else None
    if nom and modele_en_place(nom):   # modèle déjà là : rien à demander à Hugging Face
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    t0 = time.time()
    model, meta = whisperx.load_align_model(language_code=langue, device="cpu", model_name=nom, model_dir=MODELES,
                                            model_cache_only=bool(nom) and modele_en_place(nom))
    son = torch.from_numpy(whisperx.load_audio(audio))
    duree = son.shape[-1] / SR
    mots = [m for m in json.load(open(entree, encoding="utf-8")) if m.get("w", "").strip()]
    sil = json.load(open(silences, encoding="utf-8")) if silences else silences_du_son(audio)
    segs = par_segment(mots, montage) if montage else decouper(mots, sil, duree)
    sortie_mots = [dict(m) for m in mots]
    scores = [None] * len(mots)
    gardes = []
    for i0, i1, t1, t2 in segs:
        dits = [dit(m["w"]) for m in mots[i0:i1]]
        texte = " ".join(dits)
        try:
            res = whisperx.align([{"start": t1, "end": t2, "text": texte}], model, meta, son, "cpu",
                                 return_char_alignments=False)
            ws = res["word_segments"]
        except Exception:   # un passage qui ne se cale pas garde ses temps
            ws = []
        if len(ws) != i1 - i0 or any(w["word"].strip() != d for w, d in zip(ws, dits)):
            gardes.append({"de": t1, "a": t2, "texte": texte[:80]})
            continue
        for k, w in enumerate(ws):
            if "start" in w and "end" in w and w["end"] >= w["start"]:
                sortie_mots[i0 + k]["s"] = round(float(w["start"]), 3)
                sortie_mots[i0 + k]["e"] = round(float(w["end"]), 3)
                scores[i0 + k] = w.get("score")
    # le modèle étire parfois le dernier mot d'une phrase dans le silence qui suit (ou fait commencer un mot avant la fin
    # d'un silence) : la fin s'arrête au début du silence, le début attend sa fin, si le mot garde une partie audible
    bornes_sil = [(a, b) for a, b in sil if b - a >= 0.3]
    rognes = 0
    for k in cales_idx(scores):
        m = sortie_mots[k]
        for a, b in bornes_sil:
            if m["s"] < a < m["e"] and a - m["s"] >= 0.05 and m["e"] - a > 0.05:
                m["e"] = round(a + 0.03, 3)
                rognes += 1
            if m["s"] < b < m["e"] and m["e"] - b >= 0.05 and b - m["s"] > 0.05:
                m["s"] = round(b - 0.03, 3)
                rognes += 1
    # ordre et durées : un début jamais avant celui du mot précédent, une fin jamais après le début du suivant
    for k in range(1, len(sortie_mots)):
        if sortie_mots[k]["s"] < sortie_mots[k - 1]["s"]:
            sortie_mots[k]["s"] = sortie_mots[k - 1]["s"]
    for k in range(len(sortie_mots)):
        nxt = sortie_mots[k + 1]["s"] if k + 1 < len(sortie_mots) else duree
        sortie_mots[k]["e"] = round(min(max(sortie_mots[k]["e"], sortie_mots[k]["s"] + 0.04), max(nxt, sortie_mots[k]["s"] + 0.04)), 3)
    json.dump(sortie_mots, open(sortie, "w", encoding="utf-8"), ensure_ascii=False)
    base = sortie[:-5] if sortie.endswith(".json") else sortie
    ecrire_txt(sortie_mots, base + ".txt")
    cales = [k for k in range(len(mots)) if scores[k] is not None]
    deltas = [abs(sortie_mots[k]["s"] - mots[k]["s"]) * 1000 for k in cales]
    q = sorted(deltas)
    rapport = {
        "mots": len(mots), "cales": len(cales), "gardes": len(mots) - len(cales), "passages": len(segs),
        "passages_gardes": gardes,
        "decalage_debut_ms": {"median": round(statistics.median(q)) if q else None,
                              "p90": round(q[int(0.9 * (len(q) - 1))]) if q else None, "max": round(q[-1]) if q else None},
        "deplaces_plus_100ms": sum(d > 100 for d in deltas),
        "bords_rognes_sur_un_silence": rognes,
        "dans_un_silence": {"avant": dans_un_silence(mots, sil), "apres": dans_un_silence(sortie_mots, sil)} if sil else None,
        "silences": "fichier donné" if silences else "repérés dans le son (silencedetect -32 dB, 0,3 s)",
        "secondes": round(time.time() - t0, 1),
        "detail": [{"w": m["w"], "avant": [m["s"], m["e"]], "apres": [o["s"], o["e"]], "score": scores[k]}
                   for k, (m, o) in enumerate(zip(mots, sortie_mots))],
    }
    json.dump(rapport, open(base + "_rapport.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{len(cales)} mots calés sur {len(mots)} ({len(gardes)} passage(s) gardé(s) tel(s) quel(s)) en {rapport['secondes']} s")
    if q:
        print(f"décalage des débuts : médian {rapport['decalage_debut_ms']['median']} ms, 90 % sous "
              f"{rapport['decalage_debut_ms']['p90']} ms, au plus {rapport['decalage_debut_ms']['max']} ms ; "
              f"{rapport['deplaces_plus_100ms']} mot(s) déplacé(s) de plus de 100 ms")
    if sil:
        print(f"mots posés dans un silence : {rapport['dans_un_silence']['avant']} avant, {rapport['dans_un_silence']['apres']} après "
              f"({rognes} bord(s) de mot ramené(s) au bord d'un silence)")
    print(f"-> {sortie}, {base}.txt, {base}_rapport.json")


def main():
    a = sys.argv[1:]
    if a[:1] == ["installer"]:
        return installer()
    if len(a) < 3 or a[0].startswith("-"):
        sys.exit(__doc__)
    try:
        import whisperx  # noqa: F401
    except ImportError:
        if os.path.exists(PY_VENV) and os.path.realpath(sys.prefix) != os.path.realpath(VENV):   # le python du venv est un lien
            os.execv(PY_VENV, [PY_VENV, os.path.abspath(__file__), *a])
        sys.exit("WhisperX absent : python3 caler_mots.py installer (ou bash setup.sh ~/models --whisperx)")

    def opt(nom):
        return a[a.index(nom) + 1] if nom in a and a.index(nom) + 1 < len(a) else None
    caler(a[0], a[1], a[2], silences=opt("--silences"), langue=opt("--langue"), montage=opt("--montage"))


if __name__ == "__main__":
    main()
