"""Pose les sept effets du kit sur une vidéo verticale : navigateur animé, téléphone 3D, titre en éclat de verre,
orbite 3D autour de la tête, arrêt sur image annoté, snap zoom avec whoosh, conversation qui envahit l'écran.

Usage : python3 effets.py plan.json            (un exemple complet : effets/exemple.json)
        python3 effets.py plan.json --apercu   (rendu rapide : CRF 26, sans le nettoyage final)

Le plan (JSON) :
{
  "source": "montage.mp4", "sortie": "Sortie.mp4",
  "charte": {"c_fond": "#15171C", "c_accent": "#3EC6FF", "c_texte": "#FFFFFF", "c_encre": "#15171C", "police": "inter"},
  "effets": [
    {"type": "snapzoom", "t": 2.1, "zoom": 1.38, "tenue": 0.9, "retour": true},
    {"type": "orbite", "t": 4.0, "duree": 3.5, "mots": ["SOUS-TITRES", "ZOOMS", "COUPES"]},
    {"type": "arret", "t": 8.0, "duree": 2.2, "style": "photo", "mode": "pause",
     "annotations": [{"type": "cercle", "x": 540, "y": 640, "rx": 170, "ry": 210, "t": 0.25, "d": 0.45}]},
    {"type": "navigateur", "t": 11.0, "duree": 4.4, "url": "exemple.fr", "image": "page.png", "clic": [940, 720], "t_clic": 3.3},
    {"type": "telephone", "t": 16.0, "duree": 4.0, "video": "clip.mp4", "debut": 0.0, "sortie": "plein_ecran"},
    {"type": "eclat", "t": 21.0, "duree": 2.8, "titre": "MONTÉE|PAR CLAUDE", "mode": "eclate"},
    {"type": "conversation", "t": 24.0, "duree": 6.0, "messages": [{"de": "moi", "texte": "Monte ma vidéo", "t": 0.3}],
     "t_envahir": 4.9, "mot_final": "PRÊT À PUBLIER"}
  ]
}

Tous les « t » des effets sont des temps de la source. Un arrêt en mode « pause » fige l'image et coupe le son pendant
sa durée : la vidéo s'allonge d'autant, et tout ce qui suit est décalé tout seul. En mode « voix », l'image se fige
mais le son continue, puis l'image reprend à l'instant où en est la voix.
Ce que chaque effet accepte en plus (centre de l'orbite ou du zoom, décor flou sous le navigateur et le téléphone, etc.) :
LISEZ-MOI.md, « Les sept effets ». Le centre du snap zoom et de l'orbite se trouve seul (détection du visage) si le plan
ne le donne pas. Les bruitages viennent du kit (~/sfx ou le dossier sfx) et chaque son posé entre dans le journal
NOM.bruitages.json, que lit outils/oreilles.py synchro. Son à -14 LUFS, H.264 CRF 18, fichier nettoyé.
Préalable : bash preparer.sh (une fois par session) ; pour l'orbite, le modèle u2net de kit/setup.sh."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.join(ICI, "projet")
HF = os.path.join(ICI, "node_modules", ".bin", "hyperframes")
W, H, FPS, SR = 1080, 1920, 30, 48000
ETAPE = "hyperframes/effets.py"


# ------------------------------------------------------------------ outils
def sonde(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", f],
                       capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    return float(d["format"]["duration"]), any(s.get("codec_type") == "audio" for s in d.get("streams", []))


def dossier_sons():
    for d in (os.environ.get("SFX"), os.path.expanduser("~/sfx"), os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, "sons.json")):
            return os.path.abspath(d)
    sys.exit("bruitages introuvables (~/sfx ou dossier sfx du kit)")


def image_a(video, t):
    """Une image de la vidéo à l'instant t, en RGB 1080 x 1920."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1",
                        "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24" % (W, H, W, H),
                        "-f", "rawvideo", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout[:W * H * 3], np.uint8).reshape(H, W, 3)


def visage(img):
    """Centre et largeur de la tête : le plus grand visage de face (OpenCV) si ses modèles sont là, sinon le haut du
    détourage de la personne (u2net du kit). None si rien n'est trouvé."""
    fichier = os.path.join(getattr(getattr(cv2, "data", None), "haarcascades", ""), "haarcascade_frontalface_default.xml")
    if os.path.exists(fichier):
        v = cv2.CascadeClassifier(fichier).detectMultiScale(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY), scaleFactor=1.08,
                                                            minNeighbors=6, minSize=(90, 90))
        if len(v):
            x, y, w, h = max(v, key=lambda r: r[2] * r[3])
            return (x + w / 2.0, y + h / 2.0, float(w))
    try:
        sys.path.insert(0, os.path.join(ICI, "..", "kit"))
        from segment import person_mask
    except Exception:
        return None
    return tete(person_mask(cv2.cvtColor(img, cv2.COLOR_RGB2BGR)))


def tete(masque):
    """La tête d'après un détourage : le haut de la plus grande silhouette (centre x, centre y, largeur)."""
    m = (masque > 0.5).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    if n < 2:
        return None
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = lab == k
    lignes = np.where(m.sum(axis=1) > 40)[0]
    if len(lignes) == 0:
        return None
    y0 = int(lignes[0])
    bande = m[y0:y0 + int(0.11 * H)]
    rang = bande.sum(axis=1)
    larg = float(np.median(rang[rang > 0]))
    cx = float((bande * np.arange(W)[None, :]).sum() / max(1, bande.sum()))
    return (cx, y0 + 0.055 * H, larg * 0.95)


CACHE = os.path.expanduser(os.environ.get("EFFETS_CACHE", "~/.cache/kit-effets"))


def rendre(page, variables, duree, sortie, remplacer=None):
    """Rend une page du projet en images PNG transparentes (une par image de la vidéo) ; renvoie leurs chemins.
    Un calque déjà rendu avec la même page, les mêmes variables et la même durée est repris du cache (~/.cache/kit-effets)."""
    import hashlib
    html = open(os.path.join(PROJET, page + ".html"), encoding="utf-8").read()
    cle = hashlib.sha1(json.dumps([html, open(os.path.join(PROJET, "assets", "js", "effets.js"), encoding="utf-8").read(),
                                   variables, round(duree, 4), remplacer or {}], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    deja = os.path.join(CACHE, page + "-" + cle)
    attendu = int(round(duree * FPS))
    if os.path.isdir(deja) and len([f for f in os.listdir(deja) if f.endswith(".png")]) >= attendu:
        return [os.path.join(deja, f) for f in sorted(os.listdir(deja)) if f.endswith(".png")]
    sortie = deja
    os.makedirs(CACHE, exist_ok=True)
    import re
    html = re.sub(r'data-duration="[0-9.]+"', 'data-duration="%s"' % ("%.4f" % duree).rstrip("0").rstrip("."), html)
    for a, b in (remplacer or {}).items():
        html = html.replace(a, b)
    # seules les variables que la page déclare partent au rendu (HyperFrames refuse les autres)
    m = re.search(r"data-composition-variables='(.*?)'>", html, re.S)
    declarees = {v["id"] for v in json.loads(m.group(1))} if m else set(variables)
    variables = {k: v for k, v in variables.items() if k in declarees}
    nom = "rendu-%s-%d-%d.html" % (page, os.getpid(), abs(hash(sortie)) % 10000)
    open(os.path.join(PROJET, nom), "w", encoding="utf-8").write(html)
    env = dict(os.environ)
    if not env.get("PUPPETEER_EXECUTABLE_PATH"):
        for c in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
            if os.path.exists(c):
                env["PUPPETEER_EXECUTABLE_PATH"] = c
                break
    if os.path.exists(sortie):
        shutil.rmtree(sortie)
    try:
        # rendu détaché : HyperFrames s'arrête sinon quand le terminal qui a lancé le script se ferme
        env["HYPERFRAMES_RENDER_DETACHED"] = "1"
        r = subprocess.run([HF, "render", "-c", nom, "--variables", json.dumps(variables, ensure_ascii=False), "-o", sortie,
                            "--format", "png-sequence", "--workers", "2", "--strict-variables"],
                           cwd=PROJET, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, start_new_session=True)
    finally:
        os.remove(os.path.join(PROJET, nom))
    if r.returncode != 0 or not os.path.isdir(sortie):
        sys.stderr.write(r.stdout[-3000:] + r.stderr[-3000:])
        sys.exit("rendu HyperFrames en échec : " + page)
    return [os.path.join(sortie, f) for f in sorted(os.listdir(sortie)) if f.endswith(".png")]


def calque(chemins, i):
    """Image i d'un calque (RGB float, alpha float), ou None hors du calque."""
    if i < 0 or i >= len(chemins):
        return None
    im = cv2.imread(chemins[i], cv2.IMREAD_UNCHANGED)
    if im is None:
        return None
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    rgb = cv2.cvtColor(im[:, :, :3], cv2.COLOR_BGR2RGB).astype(np.float32)
    if im.shape[2] < 4:                       # image entièrement opaque : HyperFrames l'écrit sans alpha
        return rgb, np.ones((H, W, 1), np.float32)
    return rgb, im[:, :, 3:4].astype(np.float32) / 255.0


def decaler(c, dx, dy):
    if c is None or (abs(dx) < 0.5 and abs(dy) < 0.5):
        return c
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(c[0], M, (W, H)), cv2.warpAffine(c[1][:, :, 0], M, (W, H))[:, :, None]


def poser(base, c, masque=None):
    if c is None:
        return base
    rgb, a = c
    if masque is not None:
        a = a * masque
    return base * (1 - a) + rgb * a


def flou(img, k=0.82):
    petit = cv2.resize(img, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
    petit = cv2.GaussianBlur(petit, (0, 0), 7)
    return cv2.resize(petit, (W, H), interpolation=cv2.INTER_LINEAR) * k


def lisse(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def sortie3(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def ressort(t, raideur=9.0, amorti=7.0):
    return 0.0 if t <= 0 else 1 - np.exp(-amorti * t) * np.cos(raideur * t)


# ------------------------------------------------------------------ préparation des effets
def copier_asset(chemin, nom):
    """Copie un fichier dans projet/assets/tmp (dossier ignoré par git), sous un nom tiré de son contenu."""
    import hashlib
    os.makedirs(os.path.join(PROJET, "assets", "tmp"), exist_ok=True)
    h = hashlib.sha1(open(chemin, "rb").read()).hexdigest()[:12]
    dest = os.path.join("assets", "tmp", "%s%s" % (h, os.path.splitext(nom)[1]))
    if not os.path.exists(os.path.join(PROJET, dest)):
        shutil.copy(chemin, os.path.join(PROJET, dest))
    return dest


def preparer(e, k, travail, charte, source, carte):
    """Rend les calques d'un effet et calcule ses instants (sortie) et ses bruitages. carte : temps source -> sortie."""
    typ, T = e["type"], carte(e["t"])
    e["_t"] = T
    d = e.get("duree")
    sons = []                       # (instant de sortie, rôle ou fichier, gain, ancre, debut, fin)
    variables = dict(charte)
    dos = os.path.join(travail, "%02d-%s" % (k, typ))
    if typ == "snapzoom":                    # t : l'instant du coup de zoom (un claquement de doigts, un mot)
        img = image_a(source, e["t"])
        v = visage(img)
        if e.get("centre"):
            e["_centre"] = tuple(e["centre"])
        elif v:
            e["_centre"] = (v[0], v[1] - 0.05 * v[2])
        else:
            e["_centre"] = (W / 2, H * 0.36)
        tenue, approche = e.get("tenue", 0.9), e.get("approche", 0.5)
        impact = T
        e["_t"] = T - approche
        e["_fin"] = impact + tenue + (0.18 if e.get("retour", True) else 0)
        e["_impact"] = impact
        sons += [(impact - 0.13, "whoosh", 0.40, 0, 0, None), (impact, "boom", 0.22, None, 0, None)]
        if e.get("retour", True):
            sons.append((impact + tenue - 0.06, "whoosh", 0.3, 0, 0, None))
    elif typ == "orbite":
        v = None if e.get("carte") else visage(image_a(source, e["t"]))
        cx, cy, larg = (v[0], v[1], v[2]) if v else (W / 2, H * 0.36, 240)
        if e.get("centre"):
            cx, cy = e["centre"]
        e["_tete"] = (cx, cy)
        variables.update({"mots": "|".join(e.get("mots", ["SOUS-TITRES", "ZOOMS", "COUPES"])), "cx": round(cx, 1),
                          "cy": round(cy - (0 if e.get("carte") else 0.08 * larg), 1), "rayon": e.get("rayon", round(max(300, 1.75 * larg))),
                          "vitesse": e.get("vitesse", 1.25), "inclinaison": e.get("inclinaison", 17), "roulis": e.get("roulis", -8)})
        e["_arriere"] = rendre("orbite", dict(variables, couche="arriere"), d, dos + "-arriere")
        e["_avant"] = rendre("orbite", dict(variables, couche="avant"), d, dos + "-avant")
        if e.get("carte"):                  # l'anneau tourne autour d'une carte (un titre) et non d'une tête
            e["_carte"] = rendre("carte", dict(charte, elements=json.dumps(e["carte"], ensure_ascii=False),
                                               t_sortie=e.get("carte_sortie", round(d - 0.45, 3))), d, dos + "-carte")
            e["suivre"] = False
        e["_fin"] = T + d
        sons += [(T, "whoosh", 0.38, 0, 0, None), (T + 0.12, "pop", 0.3, None, 0, None), (T + d - 0.42, "whoosh", 0.3, 0, 0, None)]
    elif typ == "arret":
        variables["annotations"] = json.dumps(e.get("annotations", []), ensure_ascii=False)
        variables["epaisseur"] = e.get("epaisseur", 11)
        e["_annot"] = rendre("annotation", variables, d, dos)
        e["_fin"] = T + d
        sons.append((T, "obturateur", 0.6, None, 0, None))
        for a in e.get("annotations", []):
            if a.get("type") != "texte":
                sons.append((T + a.get("t", 0), "feutre", 0.12, None, 1.80, 2.30))
        sons.append((T + d - 0.12, "whoosh", 0.32, 0, 0, None))
    elif typ == "navigateur":
        page = '<img src="%s" alt="">' % copier_asset(e["image"], "page" + os.path.splitext(e["image"])[1]) if e.get("image") else ""
        url = e.get("url", "exemple.fr")
        variables.update({"url": url, "titre_onglet": e.get("titre_onglet", url), "vitesse": e.get("vitesse", 30),
                          "t_frappe": e.get("t_frappe", 0.5), "defilement": e.get("defilement", 0),
                          "d_defile": e.get("d_defile", 1.4), "theme": e.get("theme", "clair"),
                          "echelle": e.get("echelle", 1), "y": e.get("y", 960)})
        if e.get("clic"):
            variables.update({"clic_x": e["clic"][0], "clic_y": e["clic"][1], "t_clic": e.get("t_clic", -1)})
        e["_calque"] = rendre("navigateur", variables, d, dos, {"<!--PAGE-->": page})
        e["_fin"] = T + d
        tf, vit = variables["t_frappe"], variables["vitesse"]
        t_entree = tf + len(url) / vit + 0.12
        sons += [(T, "whoosh", 0.36, 0, 0, None),
                 (T + tf, "clavier", 1.1, 0, 0.0, min(3.3, len(url) / vit + 0.05)),
                 (T + t_entree, "clic", 1.2, None, 0, None)]
        if e.get("clic"):
            sons.append((T + e.get("t_clic", t_entree + 0.5 + 0.35 + variables["d_defile"] + 0.55), "clic", 1.2, None, 0, None))
    elif typ == "telephone":
        media = ""
        if e.get("video"):
            clip = os.path.join(travail, "%02d-clip.mp4" % k)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % e.get("debut", 0), "-i", e["video"], "-t", "%.3f" % (d + 0.2),
                            "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d" % (W, H, W, H, FPS),
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", clip], check=True)
            src = copier_asset(clip, "clip.mp4")
            media = ('<video id="media" class="clip" src="%s" data-start="0" data-duration="%.3f" data-media-start="0" muted playsinline></video>'
                     % (src, d))
        elif e.get("image"):
            media = '<img src="%s" alt="">' % copier_asset(e["image"], "ecran" + os.path.splitext(e["image"])[1])
        variables.update({"entree": e.get("entree", "bas"), "sortie": e.get("sortie", "plein_ecran"), "echelle": e.get("echelle", 1.22),
                          "y": e.get("y", 960)})
        e["_calque"] = rendre("telephone", variables, d, dos, {"<!--MEDIA-->": media})
        e["_fin"] = T + d
        sons += [(T, "whoosh", 0.38, 0, 0, None)]
        if e.get("sortie", "plein_ecran") != "aucune":
            sons.append((T + d - 0.7, "whoosh", 0.36, 0, 0, None))
    elif typ == "eclat":
        ta, ti = e.get("t_arrivee", 0.45), e.get("t_impact", 1.3)
        variables.update({"titre": e.get("titre", "TITRE"), "sous_titre": e.get("sous_titre", ""), "mode": e.get("mode", "eclate"),
                          "t_arrivee": ta, "t_impact": ti, "y": e.get("y", 760),
                          "impact_x": e.get("impact_x", -0.3), "impact_y": e.get("impact_y", 0.15)})
        e["_calque"] = rendre("eclat", variables, d, dos)
        e["_fin"] = T + d
        # gains baissés d'environ 6 dB le 6/12/2026, à son oreille : « le son du début et de la fin est trop fort pour le
        # titre éclaté » (l'arrivée dépassait la voix de 2 à 3 dB en sonie momentanée)
        sons += [(T + ta - 0.2, "whoosh", 0.2, 0, 0, None), (T + ta, "boom", 0.08, None, 0, None)]
        if e.get("mode", "eclate") != "assemble":
            sons += [(T + ti, "verre", 0.7, None, 0, None), (T + ti, "boom", 0.12, None, 0, None)]
    elif typ == "conversation":
        msgs = []
        for i, m in enumerate(e.get("messages", [])):
            m = dict(m)
            if m.get("piece"):
                m["piece"] = copier_asset(m["piece"], "piece%d%s" % (i, os.path.splitext(m["piece"])[1]))
            msgs.append(m)
            sons.append((T + m["t"], "pop", 0.42 if m.get("de") == "moi" else 0.34, None, 0, None))
            for j, _ in enumerate(m.get("coches", [])):
                sons.append((T + m["t"] + 0.45 + j * 0.38, "pop", 0.18, None, 0, None))
        variables.update({"messages": json.dumps(msgs, ensure_ascii=False), "nom": e.get("nom", "Claude"),
                          "t_envahir": e.get("t_envahir", -1), "mot_final": e.get("mot_final", ""), "y_bas": e.get("y_bas", 1400),
                          "taille": e.get("taille", 46)})
        e["_calque"] = rendre("conversation", variables, d, dos)
        e["_fin"] = T + d
        if e.get("t_envahir", -1) >= 0:
            sons += [(T + e["t_envahir"], "whoosh", 0.4, 0, 0, None), (T + e["t_envahir"] + 0.75, "boom", 0.3, None, 0, None)]
    elif typ == "carte":                      # carte de textes (motion) : étiquette, titre, pastilles, liens, numéro
        variables.update({"elements": json.dumps(e.get("elements", []), ensure_ascii=False), "t_sortie": e.get("t_sortie", -1)})
        e["_calque"] = rendre("carte", variables, d, dos)
        e["_fin"] = T + d
        for el in e.get("elements", []):
            if el.get("son", True):
                sons.append((T + el.get("t", 0), "pop" if el.get("type") in ("kicker", "numero", "pastilles", "lien", "etape") else "whoosh",
                             0.3 if el.get("type") != "titre" else 0.22, None if el.get("type") != "titre" else 0, 0, None))
    else:
        sys.exit("effet inconnu : %s" % typ)
    g = float(e.get("gain_sons", 1.0))          # plus fort ou plus doux : tous les bruitages de l'effet d'un coup
    e["_sons"] = [(t, r, gain * g, an, de, fi) for (t, r, gain, an, de, fi) in sons]


# ------------------------------------------------------------------ image par image
def snapzoom(img, e, t):
    """Approche lente, coup de zoom très court (flou de mouvement), tremblement, éclair, puis retour."""
    imp, cx, cy = e["_impact"], e["_centre"][0], e["_centre"][1]
    Z = e.get("zoom", 1.38)
    tenue = e.get("tenue", 0.9)

    def z_de(u):
        if u < imp:
            return 1 + 0.045 * lisse((u - e["_t"]) / max(0.01, imp - e["_t"]))
        if u < imp + tenue:
            return 1.045 + (Z - 1.045) * sortie3((u - imp) / 0.1)
        if e.get("retour", True):
            return Z + (1 - Z) * sortie3((u - imp - tenue) / 0.12)
        return Z
    n = 9 if (imp - 0.02 <= t <= imp + 0.12) or (imp + tenue - 0.02 <= t <= imp + tenue + 0.14) else 1
    acc = np.zeros_like(img)
    for s in range(n):
        u = t - (1.0 / FPS) * (s / max(1, n - 1)) * 0.9 if n > 1 else t
        z = z_de(u)
        dt = u - imp
        tx = ty = 0.0
        if dt >= 0:
            tx = 16 * np.exp(-dt / 0.11) * np.sin(dt * 95)
            ty = 11 * np.exp(-dt / 0.11) * np.cos(dt * 83)
        M = np.float32([[z, 0, (1 - z) * cx + tx], [0, z, (1 - z) * cy + ty]])
        acc += cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    out = acc / n
    dt = t - imp
    if 0 <= dt < 0.12:                    # séparation des couleurs et éclair, très brefs
        k = 1 - dt / 0.12
        dec = int(round(9 * k))
        if dec:
            out[:, :, 0] = np.roll(out[:, :, 0], dec, axis=1)
            out[:, :, 2] = np.roll(out[:, :, 2], -dec, axis=1)
        out = out + (255 - out) * (0.38 * k)
    return out


def arret(img, e, t, annot):
    """L'image figée en photo (bordure blanche, inclinée, fond flouté) ou simple, avec les annotations par-dessus."""
    u = t - e["_t"]
    style = e.get("style", "photo")
    gris = img.mean(axis=2, keepdims=True)
    fig = img * 0.8 + gris * 0.2
    if style == "photo":
        p = ressort(u / 0.45, 10, 7.5)
        ech = 0.84 + 0.035 * (1 - p) + 0.01 * u
        ang = -2.6 * min(1.0, p)
        fond = flou(img, 0.55)
        cadre = np.full((H + 56, W + 56, 3), 250, np.float32)
        cadre[28:28 + H, 28:28 + W] = fig
        M = cv2.getRotationMatrix2D(((W + 56) / 2, (H + 56) / 2), ang, ech)
        M[0, 2] += W / 2 - (W + 56) / 2
        M[1, 2] += H / 2 - (H + 56) / 2
        alpha = cv2.warpAffine(np.ones((H + 56, W + 56), np.float32), M, (W, H))[:, :, None]
        ombre = cv2.GaussianBlur(cv2.warpAffine(np.ones((H + 56, W + 56), np.float32), M + np.float32([[0, 0, 10], [0, 0, 24]]), (W, H)), (0, 0), 22)[:, :, None]
        out = fond * (1 - 0.55 * ombre)
        out = out * (1 - alpha) + cv2.warpAffine(cadre, M, (W, H)) * alpha
        if annot is not None:                  # les annotations suivent la photo
            rgb, a = annot
            Ma = cv2.getRotationMatrix2D((W / 2, H / 2), ang, ech)
            a2 = cv2.warpAffine(a[:, :, 0], Ma, (W, H))[:, :, None]
            out = out * (1 - a2) + cv2.warpAffine(rgb, Ma, (W, H)) * a2
    else:
        z = 1 + 0.03 * min(1.0, u / max(0.1, e.get("duree", 2)))
        M = np.float32([[z, 0, (1 - z) * W / 2], [0, z, (1 - z) * H / 2]])
        out = cv2.warpAffine(fig, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        out = poser(out, annot)
    if u < 0.1:                             # éclair de l'obturateur
        out = out + (255 - out) * (0.55 * (1 - u / 0.1))
    return out


# ------------------------------------------------------------------ son
def lire_son(f, debut=0.0, fin=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.3f" % debut, "-i", f]
    if fin is not None:
        cmd += ["-t", "%.3f" % max(0.01, fin - debut)]
    cmd += ["-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


def piste(source, a_du_son, pauses, duree_sortie, effets, sons_dir):
    """Le son de la source (silence pendant les pauses), plus les bruitages ; renvoie le son et le journal."""
    n = int(round(duree_sortie * SR)) + SR
    out = np.zeros((n, 2), np.float32)
    if a_du_son:
        x = lire_son(source)
        pos_src, pos_out = 0, 0
        for (t_src, d) in pauses:              # t_src : instant de la source où l'image se fige ; d : durée ajoutée
            i = int(round(t_src * SR))
            seg = x[pos_src:i]
            out[pos_out:pos_out + len(seg)] += seg[:max(0, n - pos_out)]
            pos_out += len(seg) + int(round(d * SR))
            pos_src = i
        seg = x[pos_src:]
        m = max(0, min(len(seg), n - pos_out))
        out[pos_out:pos_out + m] += seg[:m]
    cat = json.load(open(os.path.join(sons_dir, "sons.json"), encoding="utf-8"))["sons"]
    par_role = {}
    for s in cat:
        par_role.setdefault(s["role"], []).append(s)
    impacts = ("boom", "pop", "tampon", "toc", "verre", "clic", "obturateur", "feutre")
    vus, journal = {}, []
    for e in effets:
        for (t, role, g, ancre, debut, fin) in e["_sons"]:
            variantes = par_role.get(role)
            if not variantes:
                print("bruitage absent du kit : %s (ignoré)" % role)
                continue
            s = variantes[vus.get(role, 0) % len(variantes)]
            vus[role] = vus.get(role, 0) + 1
            f = os.path.join(sons_dir, s["fichier"])
            x = lire_son(f, debut, fin) * s.get("gain", 1.0) * g
            if fin is not None and len(x) > 0:
                fo = min(len(x) // 3, int(0.04 * SR))
                x[-fo:] *= np.linspace(1, 0, fo)[:, None]
            if ancre is None:
                ancre = max(0.0, s.get("attaque", 0.0) - debut) if role in impacts else 0.0
            i0 = int(round((t - ancre) * SR))
            a0 = max(0, -i0)
            i0 = max(0, i0)
            m = max(0, min(len(x) - a0, n - i0))
            out[i0:i0 + m] += x[a0:a0 + m]
            journal.append({"t": round(t, 4), "role": role, "fichier": s["fichier"], "dossier": sons_dir, "ancre": round(ancre, 4),
                            "debut": debut, "fin": fin, "gain": round(g, 3), "etape": ETAPE})
    return out[:int(round(duree_sortie * SR))], journal


# ------------------------------------------------------------------ programme
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("--apercu", action="store_true", help="rendu rapide, sans le nettoyage final")
    a = p.parse_args()
    if not os.path.exists(HF):
        sys.exit("HyperFrames n'est pas prêt : lancer d'abord bash " + os.path.join(ICI, "preparer.sh"))
    base_plan = os.path.dirname(os.path.abspath(a.plan))
    plan = json.load(open(a.plan, encoding="utf-8"))

    def chemin(x):
        return x if os.path.isabs(x) else os.path.join(base_plan, x)
    source, sortie = chemin(plan["source"]), chemin(plan["sortie"])
    for e in plan["effets"]:
        for cle in ("image", "video"):
            if e.get(cle):
                e[cle] = chemin(e[cle])
        for m in e.get("messages", []):
            if m.get("piece"):
                m["piece"] = chemin(m["piece"])
    duree_src, a_du_son = sonde(source)
    n_src = int(round(duree_src * FPS))
    effets = sorted(plan["effets"], key=lambda e: e["t"])
    pauses = [(e["t"], e["duree"]) for e in effets if e["type"] == "arret" and e.get("mode", "pause") == "pause"]

    def carte(t_src):                       # temps de la source -> temps de la sortie
        return t_src + sum(d for (t0, d) in pauses if t0 < t_src - 1e-6)
    duree_sortie = duree_src + sum(d for _, d in pauses)
    charte = dict(plan.get("charte", {}))
    travail = tempfile.mkdtemp(prefix="effets-")
    print("calques : %d effets, rendus dans %s" % (len(effets), travail))
    for k, e in enumerate(effets):
        preparer(e, k, travail, charte, source, carte)
        print("  %-12s %6.2f s -> %6.2f s" % (e["type"], e["_t"], e["_fin"]))

    # image de la source pour chaque image de la sortie
    n_out = int(round(duree_sortie * FPS))
    gels = []                                # (début sortie, fin sortie, image source figée, effet)
    for e in effets:
        if e["type"] == "arret":
            gels.append((int(round(e["_t"] * FPS)), int(round(e["_t"] * FPS)) + int(round(e["duree"] * FPS)), int(round(e["t"] * FPS)), e))

    def src_de(o):
        for (g0, g1, fs, e) in gels:
            if g0 <= o < g1:
                return fs, e
        t_out = o / FPS
        decal = sum(d for (t0, d) in pauses if carte(t0) + d <= t_out + 1e-6)
        return min(n_src - 1, int(round((t_out - decal) * FPS))), None

    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", source, "-vf",
                            "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24" % (W, H, W, H, FPS),
                            "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    video_tmp = os.path.join(travail, "video.mp4")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264",
                            "-preset", "veryfast" if a.apercu else "fast", "-crf", "26" if a.apercu else "18", "-profile:v", "high",
                            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", video_tmp], stdin=subprocess.PIPE)
    masque_u2 = None
    if any(e["type"] == "orbite" and not e.get("carte") for e in effets):
        sys.path.insert(0, os.path.join(ICI, "..", "kit"))
        from segment import person_mask
        masque_u2 = person_mask
    lu, img = -1, None
    for o in range(n_out):
        fs, gel = src_de(o)
        while lu < fs:
            raw = dec.stdout.read(W * H * 3)
            if len(raw) < W * H * 3:
                break
            img = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            lu += 1
        t = o / FPS
        f = img.astype(np.float32)
        for e in effets:
            T0, T1 = e["_t"], e["_fin"]
            if not (T0 - 1e-6 <= t < T1):
                continue
            i = int(round((t - T0) * FPS))
            typ = e["type"]
            if typ == "snapzoom":
                f = snapzoom(f, e, t)
            elif typ == "arret" and gel is e:
                f = arret(f, e, t, calque(e["_annot"], i))
            elif typ == "orbite" and e.get("_carte"):
                f = poser(poser(poser(f, calque(e["_arriere"], i)), calque(e["_carte"], i)), calque(e["_avant"], i))
            elif typ == "orbite":
                arr, av = calque(e["_arriere"], i), calque(e["_avant"], i)
                m = masque_u2(cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
                if e.get("suivre", True):          # l'anneau suit la tête, lissé sur quelques images
                    h = tete(m)
                    if h:
                        s = e.setdefault("_suivi", [h[0], h[1]])
                        s[0] += 0.35 * (h[0] - s[0]); s[1] += 0.35 * (h[1] - s[1])
                        dx, dy = s[0] - e["_tete"][0], s[1] - e["_tete"][1]
                        arr, av = decaler(arr, dx, dy), decaler(av, dx, dy)
                if arr is not None:
                    f = poser(f, arr, 1 - np.clip(m, 0, 1)[:, :, None])
                f = poser(f, av)
            elif typ in ("navigateur", "telephone"):
                c = calque(e["_calque"], i)
                decor = e.get("decor", "flou")
                if c is not None:
                    pd = min(1.0, (t - T0) / 0.3)
                    if typ == "telephone" and e.get("sortie", "plein_ecran") == "plein_ecran":
                        pd *= 1 - min(1.0, max(0.0, (t - (T1 - 0.7)) / 0.7))
                    if decor == "flou":
                        f = f * (1 - pd) + flou(f, 0.6) * pd
                    elif decor == "noir":
                        f = f * (1 - 0.85 * pd)
                f = poser(f, c)
            else:
                f = poser(f, calque(e["_calque"], i))
        enc.stdin.write(np.clip(f + 0.5, 0, 255).astype(np.uint8).tobytes())
        if o % 60 == 0:
            print("  image %d / %d" % (o, n_out), flush=True)
    enc.stdin.close(); enc.wait(); dec.stdout.close(); dec.wait()

    # son : source + bruitages, -14 LUFS
    sons_dir = dossier_sons()
    son, journal = piste(source, a_du_son, pauses, duree_sortie, effets, sons_dir)
    wav = os.path.join(travail, "son.wav")
    import wave
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(son, -1, 1) * 32767).astype(np.int16).tobytes())
    tmp = sortie + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video_tmp, "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.94,aresample=48000",
                    "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact", "-shortest", tmp], check=True)
    if a.apercu:
        os.replace(tmp, sortie)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-map", "0", "-c", "copy", "-map_metadata", "-1",
                        "-map_metadata:s", "-1", "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
                        "-fflags", "+bitexact", "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", sortie], check=True)
        os.remove(tmp)
    sys.path.insert(0, os.path.join(ICI, "..", "kit"))
    from vidlib import write_journal
    write_journal(os.path.splitext(sortie)[0] + ".bruitages.json", journal, ETAPE)
    shutil.rmtree(travail, ignore_errors=True)
    print("effets posés : %s (%.2f s)" % (sortie, duree_sortie))


if __name__ == "__main__":
    main()
