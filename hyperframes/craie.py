"""La craie du kit : un tableau noir descend, un terrain s'y dessine, puis les joueurs et les flèches, comme sur le tableau d'un
coach à la mi-temps ; ou un chiffre et trois mots écrits à la main, sur le tableau ou sur l'image. Un type d'effets.py :
  {"type": "craie", "t": 12.0, "terrain": "foot", "titre": "LE TABLEAU DU COACH",
   "joueurs": [{"x": 22, "y": 32, "nom": "10"}, {"x": 36, "y": 21, "nom": "9"}, {"x": 34, "y": 15, "camp": "defense"}],
   "gestes": [{"type": "passe", "points": [[25, 30], [42, 11]]}, {"type": "course", "points": [[39, 20], [44, 13]]},
              {"type": "tir", "points": [[42, 9], [35, 1]]}]}

Ici se calcule tout ce qui se dessine : chaque trait est une suite de points, avec son instant et sa durée. projet/craie.html
leur donne la matière de la craie (p5.brush) et les découvre au rythme de la main. Même plan, même graine : mêmes images.
Avec un terrain, les points sont en mètres, depuis le coin en haut à gauche, but en haut ; sans terrain, en pixels.
Le bruit de la craie suit chaque trait ; sous une voix, il ne reste que le début des gestes, tout doux.
Réglages et règles : LISEZ-MOI.md, « La craie »."""
import hashlib
import html
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
POLICE = os.path.join(ICI, "polices-trait", "EMSTech.svg")
W, H, SR = 1080, 1920, 48000
ZONE = (60, 230, 850, 1440)          # zone utile d'Instagram : x0, y0, x1, y1
BLANC = "#F6F4EE"
COULEURS = {"terrain": BLANC, "attaque": "#4ECDC4", "defense": "#FF7B7B", "geste": "#FFD23F", "passe": BLANC, "texte": BLANC}
ENTREE, SORTIE, TENUE = 0.36, 0.6, 0.5     # le tableau descend ; l'éponge passe ; le dessin fini reste à l'écran


# ------------------------------------------------------------------ formes (listes de points, en pixels)
def ligne(*pts, pas=26.0):
    """Une ligne brisée, avec un point tous les 26 pixels au plus."""
    out = [list(map(float, pts[0]))]
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(round(math.dist(a, b) / pas)))
        out += [[a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n] for i in range(1, n + 1)]
    return out


def arc(c, r, a0, a1, ry=None):
    """Un arc de cercle (ou d'ellipse), d'un angle à l'autre, en degrés ; 90 est vers le bas."""
    ry = r if ry is None else ry
    n = max(8, int(round(abs(math.radians(a1 - a0)) * max(r, ry) / 20)))
    return [[c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), c[1] + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))]
            for i in range(n + 1)]


def courbe(pts, pas=20.0):
    """La courbe souple qui passe par tous les points (Catmull-Rom centripète), avec un point tous les 20 pixels."""
    if len(pts) < 3:
        return ligne(*pts, pas=pas)
    p = [np.array(q, float) for q in pts]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    out = [list(p[1])]
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
        k = [0.0]
        for u, v in ((a, b), (b, c), (c, d)):
            k.append(k[-1] + max(1e-3, float(np.linalg.norm(v - u)) ** 0.5))
        n = max(2, int(round(float(np.linalg.norm(c - b)) * 1.15 / pas)))
        for j in range(1, n + 1):
            t = k[1] + (k[2] - k[1]) * j / n
            a1 = (k[1] - t) / (k[1] - k[0]) * a + (t - k[0]) / (k[1] - k[0]) * b
            a2 = (k[2] - t) / (k[2] - k[1]) * b + (t - k[1]) / (k[2] - k[1]) * c
            a3 = (k[3] - t) / (k[3] - k[2]) * c + (t - k[2]) / (k[3] - k[2]) * d
            b1 = (k[2] - t) / (k[2] - k[0]) * a1 + (t - k[0]) / (k[2] - k[0]) * a2
            b2 = (k[3] - t) / (k[3] - k[1]) * a2 + (t - k[1]) / (k[3] - k[1]) * a3
            out.append(list((k[2] - t) / (k[2] - k[1]) * b1 + (t - k[1]) / (k[2] - k[1]) * b2))
    return out


def longueur(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def morceau(pts, l0, l1):
    """La partie d'une ligne entre deux distances parcourues depuis son départ."""
    out, s = [], 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if d < 1e-9:
            continue
        for l in (l0, l1):
            if s <= l <= s + d and (l == l0 or out):
                f = (l - s) / d
                out.append([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f])
        s += d
        if l0 < s < l1:
            out.append(list(b))
    propre = out[:1]
    for q in out[1:]:
        if math.dist(q, propre[-1]) > 0.5:
            propre.append(q)
    return propre


def pointille(pts, plein=46.0, vide=27.0):
    """Les tirets d'une ligne ; le dernier va jusqu'au bout, pour porter la pointe de la flèche."""
    L = longueur(pts)
    n = max(1, int(round((L + vide) / (plein + vide))))
    p = (L - vide * (n - 1)) / n
    return [morceau(pts, i * (p + vide), i * (p + vide) + p) for i in range(n)]


def ondule(pts, ampleur=17.0, periode=52.0, libre=64.0):
    """Le dribble des schémas de coach : la ligne ondule, puis file droit sur la fin."""
    L, out, s = longueur(pts), [], 0.0
    fin = max(0.0, L - libre)
    tours = max(1, round(fin / periode))
    fins = morceau(pts, 0, L) or pts
    dense = [fins[0]]
    for a, b in zip(fins, fins[1:]):
        n = max(1, int(math.ceil(math.dist(a, b) / 6.0)))
        dense += [[a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n] for i in range(1, n + 1)]
    for i, q in enumerate(dense):
        a, b = dense[max(0, i - 4)], dense[min(len(dense) - 1, i + 4)]
        d = math.dist(a, b) or 1.0
        k = ampleur * math.sin(2 * math.pi * tours * s / max(1.0, fin)) * min(1.0, max(0.0, (fin - s) / 26.0)) if s < fin else 0.0
        out.append([q[0] - (b[1] - a[1]) / d * k, q[1] + (b[0] - a[0]) / d * k])
        if i + 1 < len(dense):
            s += math.dist(q, dense[i + 1])
    return out[::2] + ([out[-1]] if len(out) % 2 == 0 else [])


def pointe(pts, l=54.0, ouverture=32.0):
    """Les deux traits de la pointe d'une flèche, dessinés comme à la main : on arrive sur la pointe, on repart."""
    q, L = pts[-1], longueur(pts)
    r = morceau(pts, max(0.0, L - 60.0), L)[0]
    a, o = math.atan2(q[1] - r[1], q[0] - r[0]), math.radians(ouverture)
    return [ligne([q[0] - l * math.cos(a - o), q[1] - l * math.sin(a - o)], q), ligne(q, [q[0] - l * math.cos(a + o), q[1] - l * math.sin(a + o)])]


def cote(pts, d):
    """La même ligne, décalée de d pixels sur le côté (les deux traits d'un tir)."""
    out = []
    for i, q in enumerate(pts):
        a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        n = math.dist(a, b) or 1.0
        out.append([q[0] - (b[1] - a[1]) / n * d, q[1] + (b[0] - a[0]) / n * d])
    return out


# ------------------------------------------------------------------ terrains (en mètres : largeur, longueur, but en haut)
def _terrain(sport):
    """Bornes du dessin (x0, y0, x1, y1, en mètres) et traits du terrain : fonctions de P (mètres -> pixels) et de m (pixels par
    mètre), chacune avec son épaisseur. Cotes officielles des fédérations."""
    def poly(*pts, e=1.0):
        return lambda P, m: [(ligne(*[P(*p) for p in pts]), e)]

    def rond(x, y, r, a0, a1, e=1.0):
        return lambda P, m: [(arc(P(x, y), r * m, a0, a1), e)]

    def tirets(f, plein=0.62, vide=0.42):
        return lambda P, m: [(t, e) for (pts, e) in f(P, m) for t in pointille(pts, max(16.0, plein * m), max(12.0, vide * m))]

    def suite(*fs):                                     # plusieurs morceaux d'un seul trait
        return lambda P, m: [(sum((f(P, m)[0][0][(1 if i else 0):] for i, f in enumerate(fs)), []), 1.0)]
    # un terrain de plus : un bloc ici, en mètres, et son nom dans TERRAINS (suite et tirets servent aux lignes qui tournent ou
    # en pointillés)
    if sport == "foot":                                 # demi-terrain, 68 x 52,5 m
        a = math.degrees(math.asin(5.5 / 9.15))
        return (0, -2, 68, 52.5), [poly((0, 52.5), (0, 0), (68, 0), (68, 52.5), e=1.12), poly((0, 52.5), (68, 52.5)),
                                   poly((30.34, 0), (30.34, -2), (37.66, -2), (37.66, 0), e=1.2),
                                   poly((13.84, 0), (13.84, 16.5), (54.16, 16.5), (54.16, 0)),
                                   poly((24.84, 0), (24.84, 5.5), (43.16, 5.5), (43.16, 0)), rond(34, 11, 9.15, 180 - a, a),
                                   rond(34, 11, 0.35, 0, 380), rond(34, 52.5, 9.15, 180, 360)]
    if sport == "tennis":                               # court entier, 10,97 x 23,77 m
        return (-0.9, 0, 11.87, 23.77), [poly((0, 0), (10.97, 0), (10.97, 23.77), (0, 23.77), (0, 0), e=1.12), poly((-0.9, 11.885), (11.87, 11.885), e=1.45),
                                         poly((1.37, 0), (1.37, 23.77)), poly((9.6, 0), (9.6, 23.77)), poly((1.37, 5.485), (9.6, 5.485)),
                                         poly((1.37, 18.285), (9.6, 18.285)), poly((5.485, 5.485), (5.485, 18.285))]
    if sport == "padel":                                # piste entière, 10 x 20 m, lignes de service à 6,95 m du filet
        return (0, 0, 10, 20), [poly((0, 0), (10, 0), (10, 20), (0, 20), (0, 0), e=1.3), poly((0, 10), (10, 10), e=1.45),
                                poly((0, 3.05), (10, 3.05)), poly((0, 16.95), (10, 16.95)), poly((5, 2.85), (5, 17.15))]
    if sport == "pickleball":                           # terrain entier, 6,10 x 13,41 m, zone de non-volée à 2,13 m du filet
        return (-0.45, 0, 6.55, 13.41), [poly((0, 0), (6.1, 0), (6.1, 13.41), (0, 13.41), (0, 0), e=1.12), poly((-0.45, 6.705), (6.55, 6.705), e=1.45),
                                         poly((0, 4.575), (6.1, 4.575)), poly((0, 8.835), (6.1, 8.835)), poly((3.05, 0), (3.05, 4.575)),
                                         poly((3.05, 8.835), (3.05, 13.41))]
    if sport == "badminton":                            # terrain entier, 6,10 x 13,40 m
        return (-0.35, 0, 6.45, 13.4), [poly((0, 0), (6.1, 0), (6.1, 13.4), (0, 13.4), (0, 0), e=1.12), poly((-0.35, 6.7), (6.45, 6.7), e=1.45),
                                        poly((0.46, 0), (0.46, 13.4)), poly((5.64, 0), (5.64, 13.4)), poly((0, 4.72), (6.1, 4.72)),
                                        poly((0, 8.68), (6.1, 8.68)), poly((0, 0.76), (6.1, 0.76)), poly((0, 12.64), (6.1, 12.64)),
                                        poly((3.05, 0), (3.05, 4.72)), poly((3.05, 8.68), (3.05, 13.4))]
    if sport == "ping":                                 # la table, 1,525 x 2,74 m
        return (-0.15, 0, 1.675, 2.74), [poly((0, 0), (1.525, 0), (1.525, 2.74), (0, 2.74), (0, 0), e=1.2), poly((-0.15, 1.37), (1.675, 1.37), e=1.45),
                                         poly((0.7625, 0), (0.7625, 2.74), e=0.8)]
    sys.exit("craie : terrain inconnu (%s) ; au choix : %s" % (sport, ", ".join(TERRAINS)))


TERRAINS = ("foot", "tennis", "padel", "pickleball", "badminton", "ping")


# ------------------------------------------------------------------ écriture à la main (EMS Tech, une police faite de traits)
_LETTRES = {}


def lettres():
    if not _LETTRES:
        s = open(POLICE, encoding="utf-8").read()
        for m in re.finditer(r"<glyph\s+([^>]*?)/>", s, re.S):
            a = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
            u = html.unescape(a.get("unicode", ""))
            if len(u) == 1:
                _LETTRES[u] = (float(a.get("horiz-adv-x", 378)), _chemin(a.get("d", "")))
        for u, (g, d, serre) in {"œ": ("o", "e", 95), "Œ": ("O", "E", 120)}.items():      # absentes de la police : deux lettres serrées
            (la, ta), (lb, tb) = _LETTRES[g], _LETTRES[d]
            _LETTRES[u] = (la + lb - serre, ta + [[[x + la - serre, y] for x, y in t] for t in tb])
        for u, v in {"’": "'", "‘": "'", "\u00a0": " ", "\u202f": " ", "–": "-", "…": "..."}.items():
            _LETTRES[u] = _LETTRES[v] if len(v) == 1 else (3 * 150.0, [[[x + 150 * i, y] for x, y in t] for i in range(3) for t in _LETTRES["."][1]])
    return _LETTRES


def _chemin(d):
    """Les traits d'une lettre : listes de points (unités de la police, vers le haut)."""
    out, j = [], re.findall(r"[MLC]|-?[\d.]+", d)
    i, cmd = 0, None
    while i < len(j):
        if j[i] in "MLC":
            cmd = j[i]
            i += 1
        n = 6 if cmd == "C" else 2
        v = [float(x) for x in j[i:i + n]]
        i += n
        if cmd == "M":
            out.append([v])
        elif cmd == "L":
            out[-1].append(v)
        else:
            a = out[-1][-1]
            out[-1] += [[(1 - u) ** 3 * a[k] + 3 * (1 - u) ** 2 * u * v[k] + 3 * (1 - u) * u * u * v[2 + k] + u ** 3 * v[4 + k] for k in (0, 1)]
                        for u in (0.25, 0.5, 0.75, 1.0)]
    return out


def ecrire(texte, x, y, taille, ancre="centre", largeur=780, gras=12.0):
    """Les traits d'un texte, dans l'ordre où la main les fait. « | » va à la ligne ; y est la ligne de base de la première ;
    gras : l'épaisseur du trait en pixels, pour que deux lettres ne se touchent jamais."""
    G, lignes, inconnus, ecart = lettres(), [], set(), 45.0 + 1000.0 * gras / taille
    for t in str(texte).split("|"):
        traits, cx, bord = [], 0.0, None
        for c in t.strip():
            if c not in G:
                inconnus.add(c)
                continue
            av, ts = G[c]
            if ts and bord is not None:
                gauche = min(p[0] for s in ts for p in s)
                cx = max(cx, bord + ecart - gauche)
            traits += [[[cx + p[0], p[1]] for p in s] for s in ts]
            if ts:
                bord = cx + max(p[0] for s in ts for p in s)
            cx += av
            if c == " ":
                bord = None
        x0 = min((p[0] for s in traits for p in s), default=0.0)
        x1 = max((p[0] for s in traits for p in s), default=0.0)
        lignes.append((traits, x0, x1))
    if inconnus:
        sys.exit("craie : la police à main levée n'a pas ces signes : %s" % " ".join(sorted(inconnus)))
    k = taille / 1000.0
    k *= min(1.0, largeur / max(1.0, max(x1 - x0 for _, x0, x1 in lignes) * k))
    out = []
    for i, (traits, x0, x1) in enumerate(lignes):
        dx = {"gauche": x, "droite": x - (x1 - x0) * k}.get(ancre, x - (x1 - x0) * k / 2.0)
        for s in traits:
            q = [[dx + (p[0] - x0) * k, y + i * 1.12 * taille * (k / (taille / 1000.0)) - p[1] * k] for p in s]
            out.append(q if longueur(q) > 3 else [[q[0][0] - 2.2, q[0][1]], [q[0][0] + 2.2, q[0][1] + 1.5]])     # un point : un petit coup de craie
    return out, k * 1000.0


# ------------------------------------------------------------------ le dessin : des éléments, chacun fait de traits
class Dessin:
    def __init__(self, e):
        self.alea = np.random.default_rng(int(e.get("graine", 2027)))
        self.couleurs = dict(COULEURS)
        self.couleurs.update(e.get("couleurs", {}))
        self.vitesse = float(e.get("vitesse", 1.0))
        self.bombe = e.get("matiere", "craie") == "bombe"
        self.e = float(e.get("epaisseur", 4.7))
        self.elements = []                               # {nom, t (ou None), traits : [{c, e, p, d, a (attente avant)}]}

    def couleur(self, nom):
        return self.couleurs.get(nom, nom)

    def tremble(self, pts, ampleur):
        """La main n'est pas une règle : un écart de deux ou trois pixels, qui va et vient."""
        if ampleur <= 0:
            return pts
        a, b, out = 0.0, 0.0, []
        for q in pts:
            a = a * 0.8 + (self.alea.random() - 0.5) * ampleur
            b = b * 0.8 + (self.alea.random() - 0.5) * ampleur
            out.append([q[0] + a, q[1] + b])
        return out

    def trait(self, pts, couleur, e=None, vitesse=1100.0, pose=0.04, attente=0.0, ampleur=2.4):
        pts = self.tremble(pts, ampleur)
        return {"c": self.couleur(couleur), "e": round(self.e if e is None else e, 2), "p": pts, "d": pose + longueur(pts) / vitesse, "a": attente}

    def ajouter(self, nom, traits, t=None):
        if traits:
            self.elements.append({"nom": nom, "traits": traits, "t": None if t is None else float(t)})


def dessin_terrain(D, sport, e):
    """Le terrain, à l'échelle dans son cadre ; renvoie la fonction mètres -> pixels et l'échelle."""
    (x0, y0, x1, y1), traits = _terrain(sport)
    l, h = float(e.get("largeur", 776)), float(e.get("hauteur", 940))
    m = min(l / (x1 - x0), h / (y1 - y0))
    cx, cy = float(e.get("x", 460)), float(e.get("y", 930))
    ox, oy = cx - m * (x0 + x1) / 2.0, cy - m * (y0 + y1) / 2.0

    def P(x, y):
        return [ox + x * m, oy + y * m]
    liste, premier = [], True
    for f in traits:
        for pts, ep in f(P, m):
            tr = D.trait(pts, "terrain", e=D.e * ep, vitesse=5200.0, pose=0.07, ampleur=3.0)
            tr["a"] = 0.0 if premier else -0.3 * min(liste[-1]["d"], tr["d"])       # le trait suivant part avant la fin du précédent
            premier = False
            liste.append(tr)
    D.ajouter("terrain", liste, e.get("t_terrain"))
    return P, m


def dessin_joueurs(D, joueurs, P, e):
    """Attaque en ronds, défense en croix, comme dans les manuels des entraîneurs ; le nom ou le numéro à côté ou dedans."""
    marques = dict({"attaque": "rond", "defense": "croix"}, **e.get("marques", {}))
    liste = []
    for j in joueurs:
        camp, c = j.get("camp", "attaque"), P(j["x"], j["y"])
        nom, marque = str(j.get("nom", "")), j.get("marque", marques.get(j.get("camp", "attaque"), "rond"))
        coul = j.get("couleur", camp)
        r = float(j.get("taille", e.get("taille_joueurs", 27 if not nom else 38 if marque == "rond" else 25)))
        dedans = marque == "rond" and len(nom) in (1, 2)
        if marque == "croix":
            formes = [ligne([c[0] - r, c[1] - r], [c[0] + r, c[1] + r]), ligne([c[0] + r, c[1] - r], [c[0] - r, c[1] + r])]
        elif marque == "triangle":
            formes = [ligne([c[0], c[1] - 1.15 * r], [c[0] + r, c[1] + 0.75 * r], [c[0] - r, c[1] + 0.75 * r], [c[0], c[1] - 1.15 * r])]
        elif marque == "aucune":
            formes = []
        else:
            formes = [arc(c, r, -80, 305)]
        traits = [D.trait(f, coul, vitesse=1900.0, pose=0.02, ampleur=2.0) for f in formes]
        if nom:
            t = 1.72 * r if len(nom) == 1 else 1.25 * r
            lettres_, k = ecrire(nom, c[0] if dedans or marque == "aucune" else c[0] + r + 8, c[1] + 0.34 * t if dedans or marque == "aucune" else c[1] + r + 0.42 * t,
                                 t if dedans else 1.5 * r, "centre" if dedans or marque == "aucune" else "gauche", 400)
            traits += [D.trait(q, coul, e=max(2.6, 0.58 * D.e), vitesse=1900.0, pose=0.01, ampleur=0) for q in lettres_]
        if traits:
            traits[0]["a"] = 0.03 if liste else 0.0
        liste += traits
        if j.get("t") is not None:
            for tr in traits:
                liste.remove(tr)
            traits[0]["a"] = 0.0
            D.ajouter("joueurs", traits, j["t"])
    D.ajouter("joueurs", liste, e.get("t_joueurs"))


def dessin_geste(D, g, P, m):
    """Un geste : une flèche (course, dribble, passe, tir, ecran), un trait, un mot, ce qui entoure ou souligne."""
    typ = g.get("type", "course")
    pts = [P(*p) for p in g.get("points", [])]
    c = P(g["x"], g["y"]) if "x" in g and "y" in g else None
    ep = float(g.get("epaisseur", 6.0 if D.bombe else 5.3))
    coul = g.get("couleur", "passe" if typ in ("passe", "tir") else "texte" if typ == "texte" else "geste")
    fl = ("course", "fleche", "dribble", "passe", "tir", "ecran", "ligne")
    if typ in fl and len(pts) < 2:
        sys.exit("craie : %s, il faut au moins deux points (points : [[x, y], [x, y]])" % typ)
    if typ not in fl and typ != "souligne" and c is None:
        sys.exit("craie : %s, il faut sa place (x, y)" % typ)
    tr = []
    if typ in fl:
        ch = courbe(pts) if g.get("souple", True) else ligne(*pts, pas=20)
        if longueur(ch) < 20:
            sys.exit("craie : %s, ses points sont au même endroit" % typ)
        if typ == "passe":
            tr = [D.trait(q, coul, ep * 0.92, vitesse=1500.0, pose=0.02, attente=0.02 if i else 0.0, ampleur=1.4) for i, q in enumerate(pointille(ch))]
        elif typ == "tir":
            fin = morceau(ch, 0, max(20.0, longueur(ch) - 26))
            tr = [D.trait(cote(fin, s * 9.0), coul, ep * 0.85, vitesse=1500.0, attente=0.03 if s > 0 else 0.0, ampleur=1.6) for s in (-1, 1)]
        else:
            tr = [D.trait(ondule(ch) if typ == "dribble" else ch, coul, ep, vitesse=1400.0 if typ == "dribble" else 1150.0, pose=0.06,
                          ampleur=1.4 if typ == "dribble" else 2.6)]
        if typ == "ecran":                               # l'écran : une barre en travers, au bout de la course
            q, r = ch[-1], morceau(ch, max(0.0, longueur(ch) - 60), longueur(ch))[0]
            d, l = math.dist(q, r) or 1.0, 36.0
            n = [-(q[1] - r[1]) / d * l, (q[0] - r[0]) / d * l]
            tr.append(D.trait(ligne([q[0] - n[0], q[1] - n[1]], [q[0] + n[0], q[1] + n[1]]), coul, ep * 1.15, attente=0.03))
        elif typ != "ligne":
            tr += [D.trait(q, coul, ep, vitesse=1400.0, pose=0.02, attente=0.02 if i == 0 else 0.0, ampleur=1.6)
                   for i, q in enumerate(pointe(ch, l=104.0 if D.bombe else 62.0 if typ == "tir" else 54.0, ouverture=40.0 if D.bombe or typ == "tir" else 32.0))]
    elif typ == "entoure":
        rx = float(g.get("rx", g.get("r", 1.2 if m != 1 else 62))) * m
        ry = float(g["ry"]) * m if "ry" in g else rx
        tr = [D.trait(arc(c, rx, -128, 275, ry), coul, ep, vitesse=1500.0, pose=0.06, ampleur=5.0)]
    elif typ in ("rond", "croix", "coche"):
        r = float(g.get("r", 0.55 if m != 1 else 44)) * m
        f = {"rond": [arc(c, r, -80, 305)], "croix": [ligne([c[0] - r, c[1] - r], [c[0] + r, c[1] + r]), ligne([c[0] + r, c[1] - r], [c[0] - r, c[1] + r])],
             "coche": [ligne([c[0] - r, c[1]], [c[0] - 0.3 * r, c[1] + 0.75 * r], [c[0] + 1.15 * r, c[1] - 0.95 * r])]}[typ]
        tr = [D.trait(q, coul, ep, vitesse=1300.0) for q in f]
    elif typ in ("souligne", "barre"):
        if len(pts) >= 2:
            a, b = pts[0], pts[-1]
        elif c is not None:
            l = float(g.get("largeur", 320)) / 2.0
            a, b = ([c[0] - l, c[1] + 6], [c[0] + l, c[1] - 6]) if typ == "souligne" else ([c[0] - l, c[1] + 0.16 * l], [c[0] + l, c[1] - 0.16 * l])
        else:
            sys.exit("craie : souligne, il faut sa place (x, y et largeur, ou deux points)")
        tr = [D.trait(courbe([a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 7], b]), coul, ep * 1.05, vitesse=1700.0)]
        if g.get("double", typ == "souligne"):
            tr.append(D.trait(courbe([[b[0] - 8, b[1] + 17], [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 21], [a[0] + 46, a[1] + 19]]),
                              coul, ep * 0.95, vitesse=1900.0, pose=0.02))
    elif typ == "texte":
        t = float(g.get("taille", 110))
        if not str(g.get("texte", "")).strip(" |"):
            sys.exit("craie : il manque le texte à écrire (texte)")
        fin, q = 3.0, []
        for _ in range(3):                               # l'épaisseur suit la taille réelle, qui dépend de la place que prend le texte
            q, t = ecrire(g.get("texte", ""), c[0], c[1], float(g.get("taille", 110)), g.get("ancre", "centre"), float(g.get("largeur", 780)), fin * (4.6 if D.bombe else 3.4))
            fin = float(g.get("epaisseur", min(9.0, 0.019 * t + 0.5) if D.bombe else min(7.4, max(2.3, 0.021 * t + 1.1))))
        tr = [D.trait(s, coul, fin, vitesse=1500.0 + 6.0 * t, pose=0.015, attente=0.02 if i else 0.0, ampleur=0) for i, s in enumerate(q)]
    else:
        sys.exit("craie : geste inconnu (%s) ; au choix : course, dribble, passe, tir, ecran, ligne, entoure, rond, croix, coche, souligne, barre, texte" % typ)
    D.ajouter(typ, tr, g.get("t"))


def horaire(D, debut, limite):
    """Donne à chaque trait son instant. Sans consigne, les éléments se suivent dans l'ordre ; un « t » cale un élément sur un
    mot. S'ils ne tiennent pas avant la limite, la main accélère, sans dépasser le double. Renvoie la fin du dessin."""
    k = 1.0 / max(0.1, D.vitesse)
    for essai in range(60):
        curseur = fin = debut
        for el in D.elements:
            t = curseur if el["t"] is None else el["t"]
            el["debut"] = t
            for tr in el["traits"]:
                t = max(el["debut"], t + tr["a"] * k)
                tr["t"], tr["duree"] = round(t, 4), round(tr["d"] * k, 4)
                t += tr["d"] * k
            el["fin"] = max(tr["t"] + tr["duree"] for tr in el["traits"])
            curseur, fin = el["fin"] + 0.12 * k, max(fin, el["fin"])
        if limite is None or fin <= limite + 1e-6:
            return fin
        k *= 0.96
        if k < 0.5 / max(0.1, D.vitesse):
            break
    sys.exit("craie : même deux fois plus vite, le dessin finit à %.1f s, après la limite (%.1f) : allonger duree, avancer les t, ou retirer un geste"
             % (fin, limite))


# ------------------------------------------------------------------ le bruit de la craie
def _prises(sons_dir, role):
    """Les prises du kit (rôle « craie » ou « bombe » de sons.json), en mono, avec leur force au fil du temps."""
    out = []
    for s in json.load(open(os.path.join(sons_dir, "sons.json"), encoding="utf-8"))["sons"]:
        if s["role"] != role:
            continue
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(sons_dir, s["fichier"]), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                           capture_output=True, check=True)
        x = np.frombuffer(r.stdout, np.float32).astype(np.float64)
        n = int(0.03 * SR)
        f = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
        out.append((x / max(1e-9, f.max()), f / max(1e-9, f.max())))
    return out


def _frottement(traits, prises, t0, n, alea):
    """La craie : un vrai morceau de frottement sous chaque trait, avec le petit choc quand elle touche le tableau."""
    y = np.zeros(n)
    for tr in traits:
        i, l = int((tr["t"] - t0) * SR), max(int(0.035 * SR), int(tr["duree"] * SR))
        if i >= n - 200:
            continue
        mieux = None
        for _ in range(40):                              # parmi quarante morceaux au hasard, celui où ça frotte le plus
            x, f = prises[alea.integers(len(prises))]
            if len(x) <= l + 10:
                continue
            o = alea.integers(0, len(x) - l - 5)
            s = f[o:o + l].mean() + 0.3 * alea.random()
            if mieux is None or s > mieux[0]:
                mieux = (s, x, o)
        if mieux is None:                                # trait plus long que les prises : on les met bout à bout
            x = np.concatenate([p[0] for p in prises] * (1 + l // max(1, sum(len(p[0]) for p in prises))))
            mieux = (1.0, x, 0)
        g = mieux[1][mieux[2]:mieux[2] + l].copy()
        b = min(int(0.012 * SR), l // 4)
        g[:b] *= np.linspace(0, 1, b)
        g[-b:] *= np.linspace(1, 0, b) ** 1.5
        g *= 0.12 * alea.uniform(0.8, 1.1) / max(1e-9, math.sqrt(float((g ** 2).mean())))
        m = min(l, n - i)
        y[i:i + m] += g[:m]
        c = int(0.018 * SR)
        coup = np.sin(2 * np.pi * alea.uniform(300, 420) * np.arange(c) / SR) * np.exp(-np.arange(c) / (0.0035 * SR))
        m = min(c, n - i)
        y[i:i + m] += 0.10 * alea.uniform(0.5, 1.0) * coup[:m]
    return y


def _jet(traits, prises, t0, n, alea):
    """La bombe : un seul souffle, qui s'ouvre et se referme avec le doigt ; entre deux lettres il baisse sans se couper net."""
    c, bouts = int(0.02 * SR), []
    for x, f in prises:                                  # les plateaux des jets, mis au même niveau, puis fondus l'un dans l'autre
        i = np.flatnonzero(np.diff(np.concatenate([[0], (f > 0.45).astype(int), [0]])))
        bouts += [x[a:b] / f[a:b] for a, b in zip(i[::2], i[1::2]) if b - a > 4 * c]
    souffle, w = np.zeros(n), np.linspace(0, 1, c)
    for _ in range(3):                                   # trois couches décalées : aucun morceau ne se reconnaît
        x = np.zeros(c)
        while len(x) < n:
            m = bouts[alea.integers(len(bouts))]
            m = m[alea.integers(0, max(1, len(m) - 4 * c)):]
            x = np.concatenate([x[:-c], x[-c:] * np.sqrt(1 - w) + m[:c] * np.sqrt(w), m[c:]])
        souffle += x[:n] / math.sqrt(3)
    pas = SR // 200                                      # l'ouverture, 200 fois par seconde : 20 ms pour s'ouvrir, 80 pour se fermer
    but = np.zeros(n // pas + 2)
    for tr in traits:
        a, b = int((tr["t"] - t0) * 200), int((tr["t"] - t0 + tr["duree"]) * 200)
        but[a:b + 1] = np.maximum(but[a:b + 1], alea.uniform(0.72, 1.0))
    v, ouv = 0.0, np.zeros(len(but))
    for i, u in enumerate(but):
        v += (u - v) * (0.22 if u > v else 0.06)
        ouv[i] = v
    return 0.12 * 1.2 * souffle * np.interp(np.arange(n) / pas, np.arange(len(ouv)), ouv)


def son_du_trait(traits, prises, sortie, graine, niveau, coupe=None, bombe=False):
    """Le bruit d'un élément du dessin, calé sur ses traits. Écrit le fichier, qui commence au premier trait."""
    alea = np.random.default_rng(graine)
    t0 = min(tr["t"] for tr in traits)
    fin = max(tr["t"] + tr["duree"] for tr in traits) - t0
    n = int((min(fin, coupe) if coupe else fin) * SR) + int((0.22 if bombe else 0.12) * SR)
    y = (_jet if bombe else _frottement)(traits, prises, t0, n, alea)
    b = int((0.12 if bombe or coupe else 0.05) * SR)
    y[-b:] *= np.linspace(1, 0, b)
    y = np.tanh(y * niveau / 0.12 * 1.4) / 1.4
    with wave.open(sortie, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(np.stack([y, y], 1), -1, 1) * 32767).astype(np.int16).tobytes())
    return t0


def parole(source, t0, d):
    """Vrai si quelqu'un parle (ou si une musique joue) pendant le dessin : le bruit de la craie se fait alors tout petit."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % max(0.0, t0), "-t", "%.3f" % d, "-i", source, "-map", "0:a:0?",
                        "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, np.float32)
    if len(x) < 1600:
        return False
    f = np.sqrt((x[:len(x) // 800 * 800].reshape(-1, 800) ** 2).mean(axis=1))
    return float((f > 0.012).mean()) > 0.12


# ------------------------------------------------------------------ appelé par effets.py
def preparer(e, T, variables, rendre, dos, source, sons_dir, cache):
    """Calcule le dessin, rend le calque, fabrique les sons. Renvoie les bruitages (même forme que dans effets.py)."""
    D = Dessin(e)
    if e.get("terrain"):
        P, m = dessin_terrain(D, e["terrain"], e)
    else:
        def P(x, y):
            return [float(x), float(y)]
        m = 1
    if e.get("joueurs"):
        dessin_joueurs(D, e["joueurs"], P, e)
    for g in e.get("gestes", []):
        dessin_geste(D, g, P, m)
    if not D.elements:
        sys.exit("craie : rien à dessiner (terrain, joueurs ou gestes)")
    fond = e.get("fond", "image" if D.bombe else "ardoise")
    fermeture = e.get("sortie", "eponge")
    ds = 0.0 if fermeture == "aucune" else SORTIE
    debut = float(e.get("t_dessin", ENTREE if fond != "image" else 0.12))
    d = e.get("duree")
    fin = horaire(D, debut, None if d is None else float(d) - ds - min(TENUE, 0.25))
    if d is None:
        d = round((fin + max(TENUE, float(e.get("tenue", 1.0))) + ds) * 30) / 30.0
    e["duree"] = d = float(d)
    ts = -1.0 if fermeture == "aucune" else float(e.get("t_sortie", round(d - ds, 3)))
    traits = [tr for el in D.elements for tr in el["traits"]]
    dehors = sorted({el["nom"] for el in D.elements if el["nom"] != "terrain" for tr in el["traits"] for q in tr["p"]
                     if not (ZONE[0] - 12 <= q[0] <= ZONE[2] + 30 and ZONE[1] <= q[1] <= ZONE[3])})
    if dehors:
        print("  attention : %s sort de la zone utile d'Instagram (x de %d à %d, y de %d à %d)" % (", ".join(dehors), ZONE[0], ZONE[2], ZONE[1], ZONE[3]))
    print("  craie : %d traits, dessin fini à %.2f s sur %.2f" % (len(traits), fin, d))
    variables.update({"traits": json.dumps([{"c": tr["c"], "e": tr["e"], "t": tr["t"], "d": tr["duree"], "p": [round(v, 1) for q in tr["p"] for v in q]}
                                            for tr in traits], separators=(",", ":")),
                      "tableau": fond, "titre": str(e.get("titre", "")), "t_sortie": ts, "fermeture": fermeture, "graine": int(e.get("graine", 2027))})
    for cle in ("voile", "matiere", "c_tableau", "c_etiquette", "y_titre"):
        if cle in e:
            variables[cle] = e[cle]
    e["_calque"] = rendre("craie", variables, d, dos)
    e["_fin"] = T + d
    # les sons : un par élément, à l'instant où la main le commence
    sons = [(T, "whoosh", 0.3, 0, 0, None)] if fond != "image" else []
    mode = e.get("sons", "auto")
    if mode == "auto":                                   # pendant un arrêt en pause, la source se tait : personne ne parle
        pause = any(a - 0.05 <= T and T + d <= a + b + 0.05 for a, b in e.get("_pauses", []))
        mode = "discrets" if not pause and parole(source, e["t"], d) else "tous"
    role = "bombe" if D.bombe else "craie"
    prises = _prises(sons_dir, role) if mode != "aucun" else []
    if mode != "aucun" and not prises:
        print("  bruitage absent du kit (rôle %s de sons.json) : le dessin se fait sans bruit" % role)
    os.makedirs(cache, exist_ok=True)
    for i, el in enumerate(D.elements if prises else []):
        if mode == "discrets" and el["nom"] in ("terrain", "joueurs"):
            continue
        cle = hashlib.sha1(json.dumps([[tr["t"], tr["duree"]] for tr in el["traits"]] + [mode, i, e.get("graine", 2027), len(prises)]).encode()).hexdigest()[:12]
        f = os.path.join(cache, "%s-%s-%s.wav" % (role, el["nom"], cle))
        t0 = son_du_trait(el["traits"], prises, f, int(cle[:8], 16), 0.05 if mode == "tous" else 0.022, 0.45 if mode == "discrets" else None, D.bombe)
        sons.append((T + t0, f, 1.0, 0, 0, None))
    if ts >= 0:
        sons.append((T + ts, "whoosh", 0.3, 0, 0, None))
    return sons
