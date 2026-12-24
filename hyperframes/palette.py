"""La palette télé, comme les consultants à la mi-temps : l'action revient en arrière, repart au ralenti, se fige ; un anneau
de lumière se pose sous les pieds du joueur, la trajectoire se trace et suit l'action, une étiquette dit ce qu'il faut voir.
Un effet de effets.py (type « palette »), dans le même plan que les autres.

{"type": "palette", "t": 6.0, "action": [4.0, 5.8], "rembobinage": 0.6, "vitesse": 0.4, "nom": "LA PALETTE",
 "suivis": [
   {"nom": "joueur", "clic": [4.1, 300, 1200], "anneau": true},
   {"nom": "ballon", "points": [[4.4, 360, 700, 40], [4.8, 600, 320], [5.2, 780, 520, 30]], "courbe": "lancer",
    "trace": true, "rond": true}],
 "arrets": [
   {"t": 4.4, "duree": 1.6, "titre": "LE GESTE", "note": "Une ligne|ou deux", "sur": "joueur"},
   {"t": 5.0, "duree": 1.8, "titre": "LA COURBE", "sur": "ballon",
    "traits": [{"type": "tirets", "points": [[700, 360], [770, 470], [800, 620]], "couleur": "blanc", "pointe": true}]}],
 "chrono": [4.4, 5.4]}

« t » est l'instant où la palette s'insère : l'action a déjà été vue en vrai, le bloc s'ajoute, la suite du montage se décale
toute seule. En mode « direct » (sans « t »), rien ne s'arrête et rien ne s'ajoute : l'anneau et la trace suivent l'action
pendant qu'elle se joue. Les instants sont ceux de la source, les positions sont en pixels de l'image (1080 x 1920), lues
sur la planche de suivi.py. Tous les réglages : LISEZ-MOI.md, « La palette télé »."""
import hashlib
import json
import os
import subprocess
import sys

import cv2
import numpy as np

import suivi

W, H, FPS, SR = 1080, 1920, 30, 48000
CACHE = os.path.expanduser(os.environ.get("EFFETS_CACHE", "~/.cache/kit-effets"))
RETOUR, RALENTI, ARRET = 0, 1, 2
VOLET = 6                                  # images du volet de chaque côté de la coupe


def lisse(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def sortie3(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


# ------------------------------------------------------------------ le déroulé
def direct(e):
    return e.get("mode", "replay") == "direct"


def coupe(e):
    """Pas de volet à la fin : le dernier arrêt tient jusqu'à la coupe, qui tombe sur le plan suivant."""
    return e.get("fin", "volet") == "coupe" and not direct(e)


def images_action(e):
    """D'où viennent les images de l'action : la source du montage, ou un rush à part (60 images par seconde : un ralenti
    plus net). Renvoie (fichier ou None, instant de la première image, images par seconde, nombre d'images)."""
    t0, t1 = e["action"]
    r = e.get("rush")
    fps = float(r.get("fps", 60)) if r else float(FPS)
    return (r["fichier"] if r else None), (float(r["debut"]) if r else t0), fps, int(round((t1 - t0) * fps)) + 1


def deroule(e):
    """Pour chaque image de la sortie : la phase et l'image de l'action montrée (rang, parfois entre deux images)."""
    t0, _ = e["action"]
    _, _, fps, n = images_action(e)
    phases, rangs, arrets = [], [], []
    if direct(e):
        k = int(round((n - 1) * FPS / fps)) + 1
        return [RALENTI] * k, [min(n - 1.0, i * fps / FPS) for i in range(k)], []
    nr = int(round(float(e.get("rembobinage", 0.6)) * FPS))
    for i in range(nr):
        phases.append(RETOUR)
        rangs.append((n - 1) * (1 - lisse(i / max(1.0, nr - 1.0))))
    vitesse, ici = float(e.get("vitesse", 0.45)), 0.0

    allures = [((a0 - t0) * fps, (a1 - t0) * fps, float(v)) for (a0, a1, v) in e.get("allures", [])]

    def jusque(cible, v):
        """De l'image où on en est jusqu'à la cible, à la vitesse v, sauf dans les passages qui ont la leur (« allures ») :
        le ralenti s'installe et se lâche sur trois images, sans à-coup."""
        if cible - ici < 1e-6:
            return
        g = np.linspace(ici, cible, max(2, int(round((cible - ici) * 8)) + 1))
        vites = np.full(len(g), v)
        for (a0, a1, va) in allures:
            p = np.clip(np.minimum(g - a0, a1 - g) / 3.0 + 1, 0, 1)
            vites = vites * (1 - p) + va * p
        vites = np.maximum(vites, 0.05)
        temps = np.r_[0, np.cumsum(np.diff(g) / fps / (0.5 * (vites[1:] + vites[:-1])) * FPS)]
        m = int(round(temps[-1]))
        for j in range(m):
            phases.append(RALENTI)
            rangs.append(float(np.interp(j * temps[-1] / m, temps, g)))
    for a in sorted(e.get("arrets", []), key=lambda a: a["t"]):
        cible = float(min(n - 1, max(ici, round((a["t"] - t0) * fps))))
        jusque(cible, float(a.get("vitesse", vitesse)))
        ici = cible
        d = int(round(float(a.get("duree", 1.8)) * FPS))
        arrets.append((len(phases), len(phases) + d, cible, a))
        phases += [ARRET] * d
        rangs += [cible] * d
    jusque(n - 1.0, float(e.get("vitesse_fin", vitesse)))
    return phases, rangs, arrets


def duree(e):
    return len(deroule(e)[0]) / float(FPS)


# ------------------------------------------------------------------ images entre deux images
class Entre:
    """Les images de l'action et leur détourage, à un rang quelconque : entre deux images, le mouvement est estimé (flot
    optique) et les deux voisines se rejoignent au bon endroit, au lieu de se fondre l'une dans l'autre."""

    def __init__(self, images, masques, S=None, objets=()):
        self.A, self.M, self.k, self.flots = images, masques, None, None
        self.S, self.objets, self.propres = S, objets, {}
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        self.grille = np.dstack([x, y])

    def _sans(self, k):
        """L'image k sans ses petits objets rapides, et ces objets à part : {objet: (vignette, transparence, coin, écart au
        tracé)}. Une balle de ping-pong avance de plusieurs fois sa taille d'une image à l'autre : le flot optique la
        dédoublerait. Près d'une main ou devant quelqu'un qui bouge, le flot fait mieux : on n'y touche pas."""
        if k in self.propres:
            return self.propres[k]
        self.propres = {j: v for j, v in self.propres.items() if abs(j - k) <= 2}
        f, pris = self.A[k], {}
        for n, o in enumerate(self.objets):
            if not o["trouve"][k]:
                continue
            c, r = suivi.appliquer(self.S[k], [o["scene"][k]])[0], o["rayon"][k]
            pas = [np.linalg.norm(o["scene"][j] - o["scene"][k]) for j in (k - 1, k + 1) if o["de"] <= j <= o["a"]]
            if not pas or max(pas) < 2.2 * r:                 # elle se recouvre d'une image à l'autre : le flot suffit
                continue
            R = int(round(max(1.9 * r, r + 7)))
            x0, y0 = int(round(c[0])) - R, int(round(c[1])) - R
            x1, y1 = x0 + 2 * R + 1, y0 + 2 * R + 1
            if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                continue
            ici = self.A[k][y0:y1, x0:x1]
            yy, xx = np.mgrid[y0:y1, x0:x1]
            d = np.hypot(xx - c[0], yy - c[1])
            bord, coeur = (d > 1.35 * r + 1) & (d <= R), d < 0.7 * r
            for j in (k + 1, k - 1, k + 2, k - 2):            # le décor derrière elle, pris sur une voisine où elle n'y est plus
                if not 0 <= j < len(self.A) or (o["de"] <= j <= o["a"] and np.linalg.norm(o["scene"][j] - o["scene"][k]) < 1.2 * R):
                    continue
                D = np.float64([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]]) @ self.S[k] @ np.linalg.inv(self.S[j])
                derriere = cv2.warpPerspective(self.A[j], D, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                ecart = cv2.GaussianBlur(np.abs(ici.astype(np.int16) - derriere).max(axis=2).astype(np.float32), (0, 0), 0.8)
                bruit, haut = float(np.percentile(ecart[bord], 80)), float(np.median(ecart[coeur]))
                if haut > 7.0 and bruit < max(0.45 * min(haut, 31.0), 0.22 * haut):      # un fond qui ne bouge pas, et elle s'y détache
                    break
            else:
                continue
            rond = np.clip((R - d) / (0.3 * R), 0, 1).astype(np.float32)
            t0 = max(1.3 * bruit, 0.25 * haut)
            a = np.clip((ecart - t0) / max(3.0, 0.75 * haut - t0), 0, 1) * rond
            if not pris:
                f = f.copy()
            f[y0:y1, x0:x1] = (ici * (1 - rond[:, :, None]) + derriere * rond[:, :, None] + 0.5).astype(np.uint8)
            m = np.array([(a * xx).sum(), (a * yy).sum()]) / max(1e-6, a.sum())
            pris[n] = (ici.astype(np.float32), a, (x0, y0), m - c)
        self.propres[k] = (f, pris)
        return self.propres[k]

    def _recoller(self, image, k, f):
        """Les objets rapides à leur place entre les images k et k + 1, d'après leur tracé."""
        M, pris = suivi.matrice(self.S, k + f), (self._sans(k)[1], self._sans(k + 1)[1])
        for n in set(pris[0]) | set(pris[1]):
            o = self.objets[n]
            if not o["de"] <= k + f <= o["a"]:
                continue
            ecarts = [p[n][3] for p in pris if n in p]
            e = pris[0][n][3] * (1 - f) + pris[1][n][3] * f if len(ecarts) == 2 else ecarts[0]
            c = suivi.appliquer(M, [o["scene"][k] * (1 - f) + o["scene"][k + 1] * f])[0] + e
            Q = 6 + max(p[n][1].shape[0] for p in pris if n in p) // 2
            x0, y0 = int(np.floor(c[0])) - Q, int(np.floor(c[1])) - Q
            if x0 < 0 or y0 < 0 or x0 + 2 * Q > W or y0 + 2 * Q > H:
                continue
            couvre, couleur = np.zeros((2 * Q, 2 * Q, 1), np.float32), np.zeros((2 * Q, 2 * Q, 3), np.float32)
            for j, p, poids in ((k, pris[0], 1 - f), (k + 1, pris[1], f)):
                if n not in p:
                    continue
                v, a, coin, ej = p[n]
                d = np.array(coin) + c - suivi.appliquer(self.S[j], [o["scene"][j]])[0] - ej - (x0, y0)
                T = np.float32([[1, 0, d[0]], [0, 1, d[1]]])
                va = cv2.warpAffine(a, T, (2 * Q, 2 * Q))[:, :, None] * poids
                couleur += cv2.warpAffine(v, T, (2 * Q, 2 * Q), borderMode=cv2.BORDER_REPLICATE) * va
                couvre += va
            z = image[y0:y0 + 2 * Q, x0:x0 + 2 * Q]
            z *= 1 - couvre
            z += couleur
        return image

    def _flots(self, k):
        if self.k != k:
            g = [cv2.resize(cv2.cvtColor(self._sans(j)[0], cv2.COLOR_RGB2GRAY), (W // 2, H // 2), interpolation=cv2.INTER_AREA) for j in (k, k + 1)]
            ab, ba = self.dis.calc(g[0], g[1], None), self.dis.calc(g[1], g[0], None)
            self.flots = [cv2.resize(cv2.GaussianBlur(f, (0, 0), 1.0), (W, H), interpolation=cv2.INTER_LINEAR) * 2 for f in (ab, ba)]
            self.k = k
        return self.flots

    def __call__(self, s):
        k = int(np.floor(s + 1e-6))
        f = float(s - k)
        if f < 0.04 or k + 1 >= len(self.A):
            return self.A[k], self.M[k]
        if f > 0.96:
            return self.A[k + 1], self.M[k + 1]
        ab, ba = self._flots(k)
        va = -(1 - f) * f * ab + f * f * ba                    # de l'instant voulu vers chacune des deux voisines
        vb = (1 - f) * (1 - f) * ab - f * (1 - f) * ba
        ca, cb = self.grille + va, self.grille + vb

        def prendre(u, v):
            a = cv2.remap(u, ca, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            b = cv2.remap(v, cb, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            return a, b
        a, b = prendre(self._sans(k)[0], self._sans(k + 1)[0])
        # là où les deux ne disent pas la même chose (un bras qui découvre le décor), la plus proche dans le temps l'emporte
        diff = cv2.GaussianBlur(np.abs(a.astype(np.int16) - b).max(axis=2).astype(np.float32), (0, 0), 2.0)
        p = np.clip((diff - 26) / 40.0, 0, 1)[:, :, None]
        poids = f * (1 - p) + (1.0 if f > 0.5 else 0.0) * p
        image = (a * (1 - poids) + b * poids).astype(np.float32)
        if self.objets:
            image = self._recoller(image, k, f)
        ma, mb = prendre(self.M[k], self.M[k + 1])
        return np.clip(image + 0.5, 0, 255).astype(np.uint8), np.clip(ma * (1 - f) + mb * f + 0.5, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ l'effet
def _cle(*x):
    return hashlib.sha1(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Palette:
    def __init__(self, e, source):
        self.e = e
        rush, debut, self.fps, n = images_action(e)
        video = rush or source
        self.A = suivi.lire(video, debut, n, self.fps)
        self.n = len(self.A)
        self.M = self._detourage(video, debut)
        vues = {tuple(q["vue"]) for q in e.get("suivis", []) if q.get("vue")}
        if vues:                                              # les joueurs du fond, chacun dans sa vue rapprochée
            self.M = np.max([self.M] + [self._detourage(video, debut, list(v)) for v in sorted(vues)], axis=0)
        self.S, vus = suivi.camera(self.A, self.M)
        if vus < 40:
            print("  palette : le décor donne peu de repères (%d), vérifier le suivi (suivi.py verifier)" % vus)
        self.phases, self.rangs, self.arrets = deroule(e)
        self.nb = len(self.phases)
        self._suivre()
        self.entre = Entre(self.A, self.M, self.S, [q for q in self.suivis.values() if q["genre"] == "mobile"])
        self._zooms()

    def _detourage(self, video, debut, vue=None):
        """Le détourage des personnes, calculé une fois (un tiers de seconde par image) puis repris du cache."""
        st = os.stat(video)
        cache = os.path.join(CACHE, "detourage-%s.npy" % _cle(os.path.abspath(video), st.st_size, int(st.st_mtime), round(debut, 4), self.n, self.fps, *(vue or [])))
        if os.path.exists(cache):
            return np.load(cache)
        M = suivi.detourer(video, debut, self.n, self.fps, self.A, vue)
        os.makedirs(CACHE, exist_ok=True)
        np.save(cache, M)
        return M

    def rang(self, t):
        return (float(t) - self.e["action"][0]) * self.fps

    # -------------------------------------------------------------- les suivis
    def _suivre(self):
        self.suivis = {}
        for k, q in enumerate(self.e.get("suivis", [])):
            nom = q.get("nom", "suivi%d" % (k + 1))
            if q.get("clic"):
                clics = [q["clic"]] if np.isscalar(q["clic"][0]) else q["clic"]            # plusieurs : quelqu'un le cache un moment
                j = suivi.joueur(self.M, self.S, [[self.rang(c[0])] + list(c[1:3]) for c in clics], q.get("point", "pieds"), self.A)
                if q.get("sol"):                              # des points relevés au sol remplacent la lecture du détourage
                    j["sol"] = self._relever(q["sol"])
                for (t0, t1) in q.get("sauts", []):           # en l'air : l'anneau reste au sol, sous lui
                    a, b = [int(min(max(round(self.rang(t)), 0), self.n - 1)) for t in (t0, t1)]
                    ya = j["pied"][a, 1]
                    yb = j["pied"][b, 1] if t1 <= self.e["action"][1] + 1e-6 else ya       # il retombe après l'action
                    j["sol"][a:b + 1, 1] = np.linspace(ya, yb, b - a + 1)
                j["genre"] = "joueur"
                self.suivis[nom] = dict(j, reglage=q, de=0, a=self.n - 1)
                if (~j["vu"]).any():
                    print("  palette : %s caché ou sorti sur %d images sur %d" % (nom, int((~j["vu"]).sum()), self.n))
            elif q.get("points"):
                pts = [[self.rang(p[0])] + list(p[1:]) for p in q["points"]]
                m = suivi.mobile(self.A, self.S, pts, q.get("rayon", 36), q.get("courbe", "lancer"), q.get("accroche", True),
                                 max(1, int(round(3 * self.fps / 30.0))))
                self.suivis[nom] = dict(m, reglage=q, genre="mobile")
                if q.get("accroche", True):
                    print("  palette : %s retrouvé sur %d images sur %d" % (nom, m["vus"], m["images"]))
            else:
                sys.exit("palette : le suivi « %s » n'a ni clic (un joueur) ni points (un objet)" % nom)

    def _relever(self, points):
        """Des points relevés à la main [instant, x, y] : une position dans le décor pour chaque image."""
        r = np.array([self.rang(p[0]) for p in points])
        sc = np.array([suivi.appliquer(np.linalg.inv(suivi.matrice(self.S, k)), [p[1:3]])[0] for k, p in zip(r, points)])
        return suivi._pchip(r, sc)(np.arange(self.n))

    def endroit(self, nom, k):
        """Où est un suivi à l'image k : (point du décor, rayon en pixels)."""
        q = self.suivis[nom]
        k = float(min(max(k, q["de"]), q["a"]))
        a, b = int(np.floor(k)), min(int(np.floor(k)) + 1, q["a"])
        f = k - a
        if q["genre"] == "joueur":
            haut, M = q["haut"][a], suivi.matrice(self.S, k)
            pied = suivi.appliquer(M, [q["sol"][a] * (1 - f) + q["sol"][b] * f])[0]
            y0, y1 = [int(min(max(pied[1] - v * haut, 0), H - 1)) for v in (0.74, 0.58)]      # le buste, lu dans sa silhouette
            xs = np.where(q["seul"][a][y0:y1 + 1] > 110)[1]
            p = np.array([np.median(xs) if len(xs) else pied[0], pied[1] - 0.66 * haut])
            return suivi.appliquer(np.linalg.inv(M), [p])[0], 0.13 * haut
        return q["scene"][a] * (1 - f) + q["scene"][b] * f, float(q["rayon"][a]) * 1.4

    # -------------------------------------------------------------- le cadre : un coup de zoom à l'arrêt, puis le retour
    def _zooms(self):
        self.T = np.tile(np.array([1.0, 0.0, 0.0]), (self.nb, 1))
        for x, (i0, i1, k, a) in enumerate(self.arrets):
            Z = float(a.get("zoom", self.e.get("zoom", 1.07)))
            if a.get("centre"):
                c = np.array(a["centre"], float)
            elif a.get("sur"):
                c = suivi.appliquer(suivi.matrice(self.S, k), [self.endroit(a["sur"], k)[0]])[0]
            else:
                c = np.array([W / 2.0, H * 0.42])
            c = np.clip(c, (60, 120), (W - 60, H - 120))
            suivant = self.arrets[x + 1][0] if x + 1 < len(self.arrets) else self.nb
            for i in range(i0, suivant):
                if i < i1:
                    u = (i - i0) / float(FPS)
                    z = 1 + (Z - 1) * sortie3(u / 0.6) + 0.008 * u + 0.035 * np.exp(-u / 0.07)
                    fin = z
                else:
                    z = 1 + (fin - 1) * (1 - lisse((i - i1 + 1) / (0.35 * FPS)))
                self.T[i] = (z, (1 - z) * c[0], (1 - z) * c[1])

    def cadre(self, i):
        z, x, y = self.T[i]
        return np.array([[z, 0, x], [0, z, y], [0, 0, 1.0]])

    # -------------------------------------------------------------- ce que reçoit la page
    def donnees(self):
        e, Mats = self.e, []
        for i in range(self.nb):
            M = self.cadre(i) @ suivi.matrice(self.S, self.rangs[i])
            M = M / M[2, 2]
            Mats.append([float("%.6g" % v) for v in M.ravel()[:8]])
        volet = e.get("fin", "volet") == "volet" and not direct(e)
        nr = sum(1 for p in self.phases if p == RETOUR)
        sortie, premiers = [], {}
        for (i0, _, _, a) in self.arrets:
            if a.get("sur") and a["sur"] not in premiers:
                premiers[a["sur"]] = i0
        for nom, q in self.suivis.items():
            r = q["reglage"]
            o = {"nom": nom, "couleur": r.get("couleur", "accent"), "de": q["de"], "a": q["a"], "trace": bool(r.get("trace", False)),
                 "rond": bool(r.get("rond", False)), "anneau": bool(r.get("anneau", q["genre"] == "joueur")) and q["genre"] == "joueur",
                 "on": nr if direct(e) else premiers.get(nom, nr) + 2}
            if r.get("epaisseur"):
                o["epaisseur"] = r["epaisseur"]
            o["dessous"] = bool(r.get("dessous", False))
            if q["genre"] == "joueur":
                o["de"], o["a"] = [int(min(max(round(self.rang(t)), 0), self.n - 1)) for t in r.get("trace_de_a", e["action"])]
                o["sol"] = np.round(q["sol"], 1).tolist()
                o["rs"] = np.round(q["haut"] * float(r.get("taille", 0.2)), 1).tolist()
                o["hs"] = np.round(q["haut"], 1).tolist()
                o["r"] = [1.0] * self.n
            else:
                o["r"] = np.round(q["rayon"], 1).tolist()
            ks = np.arange(o["de"], o["a"] + 1)
            fin = np.arange(o["de"], o["a"] + 1e-6, 1 / 3.0)      # trois points par image : la courbe reste lisse au ralenti
            o["q"], o["sc"] = 3, np.round(suivi._pchip(ks, q["scene"][ks])(fin), 1).tolist()
            sortie.append(o)
        arrets = []
        for (i0, i1, k, a) in self.arrets:
            Minv = np.linalg.inv(suivi.matrice(self.S, k))
            if a.get("sur"):
                c, rayon = self.endroit(a["sur"], k)
            else:
                c, rayon = suivi.appliquer(Minv, [a.get("vers", (W / 2.0, H * 0.4))])[0], a.get("rayon", 30)
            coul = a.get("couleur") or (self.suivis[a["sur"]]["reglage"].get("couleur") if a.get("sur") else None) or "accent"
            o = {"i0": i0, "i1": i1, "titre": str(a.get("titre", "")), "note": str(a.get("note", "")), "couleur": coul,
                 "ax": round(float(c[0]), 1), "ay": round(float(c[1]), 1), "rayon": round(float(rayon) * self.T[i1 - 1][0], 1),
                 "boites": self._boites(k, i1 - 1, a), "traits": []}
            q = self.suivis.get(a.get("sur"), {})
            if q.get("genre") == "joueur":                     # sa silhouette, pour que le fil de l'étiquette parte de son bord
                cs, _ = cv2.findContours((q["seul"][int(k)] > 110).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                if cs:
                    c = cv2.approxPolyDP(max(cs, key=cv2.contourArea), 5, True).reshape(-1, 2)
                    o["contour"] = np.round(suivi.appliquer(Minv, c), 1).tolist()
            if a.get("x") is not None:
                o["x"], o["y"] = a["x"], a["y"]
            for t in a.get("traits", []):
                t = dict(t)
                if t["type"] == "zone" and "points" not in t:      # une ellipse : centre et demi-axes
                    th = np.linspace(0, 2 * np.pi, 40, endpoint=False)
                    t["points"] = np.c_[t["x"] + t["rx"] * np.cos(th), t["y"] + t["ry"] * np.sin(th)].tolist()
                t["sc"] = np.round(suivi.appliquer(Minv, t.pop("points")), 1).tolist()
                o["traits"].append(t)
            arrets.append(o)
        ch, coin = e.get("chrono"), self._coin()
        return {"n": self.nb + (VOLET if volet else 0), "nb": self.nb, "fps": FPS, "M": Mats, "z": np.round(self.T[:, 0], 4).tolist(),
                "s": np.round(self.rangs, 3).tolist(), "ph": self.phases, "rew": nr, "volet": volet, "coupe": coupe(e), "fin_nette": volet or coupe(e),
                "nom": e.get("nom", "" if direct(e) else "LA PALETTE"), "xb": e.get("x_bandeau", coin[0]), "yb": e.get("y_bandeau", coin[1]),
                "chrono": {"de": round(self.rang(ch[0]), 3), "a": round(self.rang(ch[1]), 3), "fps": self.fps} if ch else None,
                "suivis": sortie, "arrets": arrets}

    def _coin(self):
        """Le coin du bandeau : celui où il gêne le moins les personnes et les tracés, en haut à gauche à égalité."""
        large, mieux = 440 if self.e.get("chrono") else 330, None
        for rang, (x, y) in enumerate(((60, 290), (850 - large, 290), (60, 1350), (850 - large, 1350))):
            cout = 0.6 * rang
            for i in range(sum(1 for p in self.phases if p == RETOUR), self.nb, 6):
                k = self.rangs[i]
                M = self.cadre(i) @ suivi.matrice(self.S, k)
                m = self.M[int(k)][y:y + 66, x:x + large]
                cout += 1.4 * float((m > 110).mean())
                for q in self.suivis.values():
                    if q["genre"] == "mobile" and k >= q["de"]:
                        P = suivi.appliquer(M, q["scene"][q["de"]:int(min(k, q["a"])) + 1])
                        P = P if q["reglage"].get("trace") else P[-1:]
                        cout += 0.5 * int(((P[:, 0] > x - 60) & (P[:, 0] < x + large + 60) & (P[:, 1] > y - 60) & (P[:, 1] < y + 126)).any())
            if mieux is None or cout < mieux[0] - 1e-6:
                mieux = (cout, x, y)
        return mieux[1:]

    def _boites(self, k, i, a):
        """Ce que l'étiquette ne doit pas cacher sur l'image arrêtée : les personnes, les objets suivis, les tracés."""
        T, out = self.cadre(i), []

        def ajouter(x0, y0, x1, y1, poids):
            p = suivi.appliquer(T, [(x0, y0), (x1, y1)])
            out.append([round(float(v), 1) for v in (p[0][0], p[0][1], p[1][0], p[1][1])] + [poids])
        m = (self.M[int(k)] > 110).astype(np.uint8)
        nb, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        for c in range(1, nb):
            if st[c, cv2.CC_STAT_AREA] > 2500:
                x, y, w, h = [int(v) for v in st[c, :4]]
                ajouter(x, y, x + w, y + h, 1.0)
        for nom, q in self.suivis.items():
            if q["genre"] == "mobile" and q["de"] <= k <= q["a"]:
                p = suivi.appliquer(suivi.matrice(self.S, k), [q["scene"][int(k)]])[0]
                r = q["rayon"][int(k)] * 1.8
                ajouter(p[0] - r, p[1] - r, p[0] + r, p[1] + r, 3.0)
            if q["genre"] == "mobile" and q["reglage"].get("trace"):
                for j in range(q["de"], int(min(k, q["a"])) + 1, 2):
                    p = suivi.appliquer(suivi.matrice(self.S, k), [q["scene"][j]])[0]
                    ajouter(p[0] - 22, p[1] - 22, p[0] + 22, p[1] + 22, 2.0)
        for t in a.get("traits", []):
            P = np.array(t.get("points", [[t.get("x", 0), t.get("y", 0)]]), float)
            for u, v in zip(P, np.r_[P[1:], P[-1:]]):
                for f in (0, 0.25, 0.5, 0.75):
                    p = u + (v - u) * f
                    ajouter(p[0] - 30, p[1] - 30, p[0] + 30, p[1] + 30, 2.0)
        return out

    # -------------------------------------------------------------- les images
    def _figer(self, x):
        """Les deux états d'une image arrêtée : telle quelle, et éclairée (le sujet garde ses couleurs, le décor recule)."""
        i0, i1, k, a = self.arrets[x]
        k = int(k)
        nette, m = self.A[k].astype(np.float32), self.M[k].astype(np.float32) / 255.0
        gris = nette @ np.array([0.299, 0.587, 0.114], np.float32)
        ombre = float(a.get("ombre", self.e.get("ombre", 0.56)))
        fond = (nette * 0.42 + gris[:, :, None] * 0.58) * (1 - ombre) * np.array([0.92, 0.98, 1.10], np.float32)
        clair = np.zeros((H, W), np.float32)
        contour = None
        vedettes = a.get("vedette", [a["sur"]] if a.get("sur") else [])
        for nom in ([vedettes] if isinstance(vedettes, str) else vedettes):
            q = self.suivis[nom]
            if q["genre"] == "joueur":
                seul = q["seul"][k].astype(np.float32) / 255.0
                clair = np.maximum(clair, seul)
                if nom != a.get("sur"):                       # éclairé, sans contour : le contour désigne le sujet
                    continue
                large = cv2.dilate(seul, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
                c = np.clip(large - seul, 0, 1)
                contour = c if contour is None else np.maximum(contour, c)
            else:
                p = suivi.appliquer(self.S[k], [q["scene"][int(min(max(k, q["de"]), q["a"]))]])[0]
                r = q["rayon"][k]
                yy, xx = np.ogrid[0:H, 0:W]
                d = np.sqrt((xx - p[0]) ** 2 + (yy - p[1]) ** 2)
                r = max(r, 16.0)                              # une petite balle garde un peu de lumière autour d'elle
                clair = np.maximum(clair, np.clip((3.4 * r - d) / (1.5 * r), 0, 1).astype(np.float32))
        for z in a.get("lumiere", []):                        # une zone à garder claire : [x, y, rx, ry]
            yy, xx = np.ogrid[0:H, 0:W]
            d = np.sqrt(((xx - z[0]) / float(z[2])) ** 2 + ((yy - z[1]) / float(z[3])) ** 2)
            clair = np.maximum(clair, np.clip((1.0 - d) / 0.32, 0, 1).astype(np.float32))
        if clair.max() == 0:                                  # rien de désigné : une lumière douce au milieu
            yy, xx = np.ogrid[0:H, 0:W]
            clair = np.clip(1.25 - np.sqrt(((xx - W / 2) / (0.62 * W)) ** 2 + ((yy - H * 0.45) / (0.5 * H)) ** 2), 0, 1).astype(np.float32)
        eclairee = fond * (1 - clair[:, :, None]) + nette * clair[:, :, None]
        return {"nette": nette, "eclairee": eclairee, "m": m, "contour": contour, "clair": clair, "fantomes": self._fantomes(k, a)}

    def _fantomes(self, k, a):
        """Le mouvement décomposé : des silhouettes prises aux instants d'avant (ou d'après), replacées dans le décor de
        l'image arrêtée. a["decompose"] : {"sur": un suivi, "instants": [...]} ou {"sur": ..., "nombre": 4}."""
        d = a.get("decompose")
        if not d:
            return []
        nom = d.get("sur", a.get("sur"))
        q = self.suivis[nom]
        if d.get("instants"):
            ks = [int(min(max(round(self.rang(t)), 0), self.n - 1)) for t in d["instants"]]
        else:
            de = int(round(self.rang(d["depuis"]))) if d.get("depuis") is not None else q["de"]
            nb = int(d.get("nombre", 4))
            ks = [int(round(v)) for v in np.linspace(max(q["de"], de), k, nb + 1)[:-1]]
        out = []
        for j in ks:
            if j == k:
                continue
            M = self.S[k] @ np.linalg.inv(self.S[j])
            if q["genre"] == "joueur":
                m = q["seul"][j]
            else:
                p, r = suivi.appliquer(self.S[j], [q["scene"][min(max(j, q["de"]), q["a"])]])[0], q["rayon"][j]
                m = np.zeros((H, W), np.uint8)
                cv2.circle(m, (int(p[0]), int(p[1])), int(r * 1.02), 255, -1, cv2.LINE_AA)
                m = cv2.GaussianBlur(m, (0, 0), 1.2)
            out.append((cv2.warpPerspective(self.A[j], M, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32),
                        cv2.warpPerspective(m, M, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32)[:, :, None] / 255.0))
        return out

    def _couleur(self, a, charte):
        c = a.get("couleur") or (self.suivis[a["sur"]]["reglage"].get("couleur") if a.get("sur") else None) or "accent"
        c = {"accent": charte.get("c_accent", "#3EC6FF"), "blanc": "#FFFFFF", "fond": charte.get("c_fond", "#15171C"), "alerte": "#E63946"}.get(c, c)
        return np.array([int(c.lstrip("#")[j:j + 2], 16) for j in (0, 2, 4)], np.float32)

    def fond(self, i, charte):
        """L'image i du bloc, sans les dessins, et le détourage des personnes à cet instant (pour ce qui passe dessous)."""
        ph, s = self.phases[i], self.rangs[i]
        T = self.cadre(i)[:2]
        if ph == RETOUR:
            return self._retour(i, int(round(s))), None
        if ph == RALENTI:
            f, m = self.entre(s)
            f, m = f.astype(np.float32), m.astype(np.float32) / 255.0
        else:
            x = next(x for x, (i0, i1, _, _) in enumerate(self.arrets) if i0 <= i < i1)
            if getattr(self, "_fige", (None,))[0] != x:
                self._fige = (x, self._figer(x))
            i0, i1, _, a = self.arrets[x]
            g, u, reste = self._fige[1], (i - i0) / float(FPS), 9.0 if coupe(self.e) and i1 >= self.nb else (i1 - i) / float(FPS)
            p = min(sortie3((u + 0.03) / 0.2), lisse(reste / 0.16))
            f, m = g["nette"] * (1 - p) + g["eclairee"] * p, g["m"]
            for j, (img, mm) in enumerate(g["fantomes"]):      # les silhouettes s'allument l'une après l'autre
                q = min(1.0, max(0.0, (u - 0.15 - 0.13 * j) / 0.12)) * min(1.0, reste / 0.16)
                q *= 0.50 + 0.38 * (j + 1) / len(g["fantomes"])
                libre = mm * (1 - g["clair"][:, :, None]) * q
                f = f * (1 - libre) + (img * 0.92 + 14) * libre
            if g["contour"] is not None:
                c = self._couleur(a, charte)
                force = p * (0.92 + 0.08 * np.sin(6.0 * u))
                halo = cv2.GaussianBlur(cv2.resize(g["contour"], (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6)
                halo = np.clip(cv2.resize(halo, (W, H)) * 1.5, 0, 1)[:, :, None] * (1 - g["clair"][:, :, None]) * 0.75 * force
                f = f + (c - f) * halo
                trait = g["contour"][:, :, None] * 0.95 * force
                f = f + (c - f) * trait
            if u < 0.1:                                        # l'éclair
                f = f + (255 - f) * (0.62 * (1 - u / 0.1))
        if abs(T[0, 0] - 1) > 1e-4:
            f = cv2.warpAffine(f, T, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            m = cv2.warpAffine(m, T, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return f, m

    def _retour(self, i, k):
        """La cassette qui revient : images qui sautent, lignes déchirées, couleurs décalées."""
        h = np.random.default_rng(700 + i)
        f = self.A[min(max(k, 0), self.n - 1)].astype(np.float32)
        lignes = np.full(H, float(h.integers(-13, 14)), np.float32)
        for _ in range(4):
            y, e = int(h.integers(0, H)), int(h.integers(24, 150))
            lignes[y:y + e] += float(h.integers(-46, 47))
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        x = x + lignes[:, None]
        r = [cv2.remap(f[:, :, c], x + d, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT) for c, d in ((0, 7), (1, 0), (2, -7))]
        f = np.dstack(r)
        gris = f.mean(axis=2, keepdims=True)
        f = (f * 0.68 + gris * 0.32) * 0.94 + 6
        f[::4] *= 0.86
        return f

    # -------------------------------------------------------------- le son
    def piste(self, source, a_du_son):
        """Le son du bloc, tiré de l'action elle-même : à l'envers et accéléré au retour, grave et étiré au ralenti, éteint à
        l'arrêt. Aucune nappe d'ambiance."""
        out = np.zeros((int(round(self.nb / float(FPS) * SR)), 2), np.float32)
        rush, debut, _, _ = images_action(self.e)
        if not a_du_son and not rush:
            return out
        d = (self.n - 1) / self.fps
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.4f" % debut, "-t", "%.4f" % (d + 0.05), "-i", rush or source,
                            "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True)
        x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
        if len(x) < SR // 10:
            return out
        # le bruit de la salle reste en retrait ; ce que quelqu'un dit (« voix » : [[début, fin]]) garde son niveau
        gain, x = float(self.e.get("gain_action", 0.8)), x.copy()
        t, force = np.arange(len(x)) / float(SR) + self.e["action"][0], np.full(len(x), 0.4, np.float32)
        for (t0, t1) in self.e.get("voix", []):
            force = np.maximum(force, 0.4 + 0.6 * np.clip(np.minimum(t - t0, t1 - t) / 0.03 + 1, 0, 1)).astype(np.float32)
        x *= force[:, None]
        i = 0
        while i < self.nb:                                    # un morceau par phase
            j = i
            while j < self.nb and self.phases[j] == self.phases[i]:
                j += 1
            if self.phases[i] != ARRET:
                n0, n1 = int(round(i / float(FPS) * SR)), int(round(j / float(FPS) * SR))
                rangs = np.array(self.rangs[i:j] + [self.rangs[min(j, self.nb - 1)]])
                pos = np.interp(np.linspace(0, j - i, n1 - n0, endpoint=False), np.arange(j - i + 1), rangs) / self.fps * SR
                bout = np.stack([np.interp(pos, np.arange(len(x)), x[:, c]) for c in (0, 1)], axis=1).astype(np.float32)
                fo = min(len(bout) // 3, int(0.03 * SR))
                fs = min(len(bout) // 3, int((0.05 if self.phases[i] == RETOUR else 0.22) * SR))
                if fo:
                    bout[:fo] *= np.linspace(0, 1, fo)[:, None]
                if fs:
                    bout[-fs:] *= (np.linspace(1, 0, fs) ** 1.5)[:, None]
                out[n0:n1] += bout * gain * (0.7 if self.phases[i] == RETOUR else 1.0)
            i = j
        return out

    def bruitages(self, T):
        """(instant de sortie, rôle, gain, ancre, début, fin) : un déclic à chaque arrêt, le marqueur sur chaque tracé, un pop
        quand un anneau se pose, un souffle au retour et au volet."""
        sons, nr, poses = [], sum(1 for p in self.phases if p == RETOUR), set()
        if nr:
            sons.append((T, "whoosh", 0.26, 0, 0, None))
        for (i0, i1, _, a) in self.arrets:
            t = T + i0 / float(FPS)
            sons.append((t, "obturateur", 0.55, None, 0, None))
            q = self.suivis.get(a.get("sur"), {})
            if q.get("genre") == "joueur" and a["sur"] not in poses and q["reglage"].get("anneau", True):
                poses.add(a["sur"])
                sons.append((t + 0.14, "pop", 0.26, None, 0, None))
            for k, o in enumerate(a.get("traits", [])):
                sons.append((t + float(o.get("t", 0.55 + 0.28 * k)), "feutre", 0.12, None, 1.80, 2.30))
        if self.e.get("fin", "volet") == "volet" and not direct(self.e):
            sons.append((T + self.nb / float(FPS) - 0.2, "whoosh", 0.34, 0, 0, None))
        return sons


# ------------------------------------------------------------------ branchement sur effets.py
def preparer(e, T, variables, source, a_du_son, rendre, dos):
    """Appelée par effets.py : suivis, calques, bruitages et son du bloc. Renvoie les bruitages."""
    p = Palette(e, source)
    e["_palette"] = p
    d = p.donnees()
    variables = dict(variables, donnees=json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    p.charte = variables
    p.volet = d["volet"]
    p.sol = rendre("palette", dict(variables, couche="sol"), p.nb / float(FPS), dos + "-sol") if (
        any(q["anneau"] or (q["trace"] and q["dessous"]) for q in d["suivis"])
        or any(t["type"] == "zone" for a in d["arrets"] for t in a["traits"])) else None
    p.dessus = rendre("palette", dict(variables, couche="dessus"), d["n"] / float(FPS), dos + "-dessus")
    e["duree"] = p.nb / float(FPS)
    e["_fin"] = T + d["n"] / float(FPS)
    if not direct(e):
        e["_piste"] = p.piste(source, a_du_son)
    return p.bruitages(T)


def verifier(e, source, pas, colonnes, sortie, cadre=(0, 0, W, H)):
    """Le suivi dessiné sur les images de l'action : à regarder avant de rendre (cadre : un morceau de l'image, agrandi)."""
    p, vues = Palette(e, source), []
    tons = [(255, 214, 0), (80, 220, 255), (255, 90, 160), (120, 255, 120)]
    for k in range(0, p.n, pas):
        im = p.A[k].copy()
        for (x, y) in ((200, 500), (880, 500), (540, 1000), (200, 1500), (880, 1500)):      # des repères collés au décor
            c = suivi.appliquer(p.S[k], [(x, y)])[0]
            cv2.drawMarker(im, (int(c[0]), int(c[1])), (255, 0, 255), cv2.MARKER_CROSS, 46, 4)
        for j, (nom, q) in enumerate(p.suivis.items()):
            ton = tons[j % len(tons)]
            if q["genre"] == "joueur":
                cs, _ = cv2.findContours((q["seul"][k] > 110).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                cv2.drawContours(im, cs, -1, ton, 4)
                c = suivi.appliquer(p.S[k], [q["sol"][k]])[0]
                r = q["haut"][k] * float(q["reglage"].get("taille", 0.2))
                cv2.ellipse(im, (int(c[0]), int(c[1])), (int(r), int(0.31 * r)), 0, 0, 360, ton, 7, cv2.LINE_AA)
            else:
                P = [suivi.appliquer(p.S[k], [q["scene"][i]])[0] for i in range(q["de"], min(k, q["a"]) + 1)]
                for u, v in zip(P, P[1:]):
                    cv2.line(im, (int(u[0]), int(u[1])), (int(v[0]), int(v[1])), ton, 7, cv2.LINE_AA)
                if q["de"] <= k <= q["a"]:
                    cv2.circle(im, (int(P[-1][0]), int(P[-1][1])), int(q["rayon"][k] * 1.15), ton, 6, cv2.LINE_AA)
        x0, y0, x1, y1 = cadre
        im, larg = im[y0:y1, x0:x1], int(1980 / colonnes)
        im = cv2.resize(im, (larg, int(larg * (y1 - y0) / (x1 - x0))), interpolation=cv2.INTER_AREA)
        suivi._texte(im, "%.2f s" % (e["action"][0] + k / p.fps), 6, im.shape[0] - 8, 0.62, (120, 255, 140))
        vues.append(im)
    cv2.imwrite(sortie, cv2.cvtColor(suivi.mosaique(vues, colonnes), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("%s : %d images de l'action, une sur %d" % (sortie, p.n, pas))
