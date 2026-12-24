"""Suivi d'une action filmée, pour la palette télé (palette.py) : le mouvement du téléphone, la trajectoire d'une balle ou
d'une planche, les pieds d'un joueur. Tout est ramené au décor : une trajectoire y reste accrochée, même quand le téléphone
panote.

Lire les positions (une planche d'images avec une grille en pixels de l'image, 1080 x 1920) :
  python3 suivi.py planche VIDEO --debut 4.0 --fin 5.8 [--pas 4] [--cadre X0 Y0 X1 Y1] [--colonnes 5] -o planche.jpg
Vérifier un suivi avant le rendu (les points, la trajectoire et l'anneau dessinés sur les images) :
  python3 suivi.py verifier PLAN.json [--effet 0] [--pas 3] [--cadre X0 Y0 X1 Y1] -o suivi.jpg

Trois à six points suffisent pour une balle : le suivi se recale seul sur l'objet (sa couleur et ce qui bouge entre deux
images), puis passe une courbe lisse. Pour un joueur, un seul clic : ses pieds se lisent au bas de son détourage.
Dépendances : opencv, numpy, onnxruntime, et le modèle de détourage vidéo RVM de la série (derriere_rvm.py), pris une fois
sur GitHub dans ~/models/rvm."""
import argparse
import json
import os
import subprocess
import sys

import cv2
import numpy as np

W, H = 1080, 1920
MODELE = os.path.expanduser(os.environ.get("RVM", "~/models/rvm/rvm_resnet50_fp32.onnx"))
ADRESSE = "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_resnet50_fp32.onnx"
CHAUFFE = 10                               # images lues avant l'action pour amorcer la mémoire du détourage


# ------------------------------------------------------------------ images
def lire(video, debut, n, fps=30):
    """n images de la vidéo à partir de l'instant debut (RGB, uint8, 1080 x 1920). Le demi-pas évite de tomber une image
    trop tard (ffmpeg arrondit l'instant demandé)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.4f" % max(0.0, debut - 0.4 / fps), "-i", video, "-vf",
                        "fps=%s,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
                        "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=rgb24" % (fps, W, H, W, H),
                        "-frames:v", str(n), "-f", "rawvideo", "-"], capture_output=True, check=True)
    k = len(r.stdout) // (W * H * 3)
    if k == 0:
        sys.exit("aucune image lue dans %s à %.2f s" % (video, debut))
    return np.frombuffer(r.stdout[:k * W * H * 3], np.uint8).reshape(k, H, W, 3)


# ------------------------------------------------------------------ mouvement du téléphone
def _passage(ga, gb, zone, seuil=1.2):
    """L'homographie qui envoie l'image a sur l'image b, d'après le décor (points suivis dans les deux sens, RANSAC)."""
    p = cv2.goodFeaturesToTrack(ga, 1400, 0.004, 8, mask=zone, blockSize=7)
    if p is None or len(p) < 24:
        return None, 0
    crit = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01)
    q, s1, _ = cv2.calcOpticalFlowPyrLK(ga, gb, p, None, winSize=(25, 25), maxLevel=4, criteria=crit)
    r, s2, _ = cv2.calcOpticalFlowPyrLK(gb, ga, q, None, winSize=(25, 25), maxLevel=4, criteria=crit)
    ok = (s1.ravel() == 1) & (s2.ravel() == 1) & (np.linalg.norm((p - r).reshape(-1, 2), axis=1) < 0.7)
    if ok.sum() < 24:
        return None, int(ok.sum())
    a, b = p[ok].reshape(-1, 2), q[ok].reshape(-1, 2)
    M, dedans = cv2.findHomography(a, b, cv2.USAC_MAGSAC, seuil, maxIters=5000, confidence=0.999)
    n = int(dedans.sum()) if dedans is not None else 0
    if M is None or n < 20 or n < 0.25 * ok.sum() or abs(np.linalg.det(M[:2, :2]) - 1) > 0.25:
        A, dedans = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=seuil * 1.5)
        if A is None:
            return None, 0
        return np.vstack([A, [0, 0, 1]]), int(dedans.sum())
    return M / M[2, 2], n


def camera(images, masques=None):
    """Le mouvement du téléphone. Renvoie S (n, 3, 3) : S[k] envoie un point du décor (repère de l'image du milieu) sur
    l'image k. Les personnes (masques) sont écartées, le reste se vote ; l'enchaînement est ensuite recalé sur l'image
    du milieu quand elles se recouvrent assez, pour ne pas dériver."""
    e = 0.5                                                   # calcul à demi-taille
    n = len(images)
    gris = [cv2.resize(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), None, fx=e, fy=e, interpolation=cv2.INTER_AREA) for f in images]
    zones = []
    for k in range(n):
        z = np.full(gris[0].shape, 255, np.uint8)
        if masques is not None:
            m = cv2.resize(masques[k], (z.shape[1], z.shape[0]), interpolation=cv2.INTER_AREA)
            z[cv2.dilate(m, np.ones((15, 15), np.uint8)) > 40] = 0
        zones.append(z)
    ref = n // 2
    S = [None] * n
    S[ref] = np.eye(3)
    pire = 10 ** 6
    for sens in (1, -1):
        k = ref
        while 0 <= k + sens < n:
            M, vus = _passage(gris[k], gris[k + sens], zones[k])
            pire = min(pire, vus)
            S[k + sens] = (np.eye(3) if M is None else M) @ S[k]
            S[k + sens] /= S[k + sens][2, 2]
            k += sens
    # recalage direct sur l'image du milieu
    for k in range(n):
        if k == ref:
            continue
        droit = cv2.warpPerspective(gris[k], np.linalg.inv(S[k]), (gris[0].shape[1], gris[0].shape[0]))
        vu = cv2.warpPerspective(zones[k], np.linalg.inv(S[k]), (gris[0].shape[1], gris[0].shape[0]))
        zone = cv2.erode(cv2.bitwise_and(zones[ref], vu), np.ones((9, 9), np.uint8))
        if (zone > 128).mean() < 0.2:
            continue
        R, vus = _passage(gris[ref], droit, zone, 1.0)
        if R is not None and vus >= 60:
            coins = np.float64([[[0, 0], [zone.shape[1], 0], [0, zone.shape[0]], [zone.shape[1], zone.shape[0]]]])
            if np.abs(cv2.perspectiveTransform(coins, R) - coins).max() < 12:
                S[k] = S[k] @ R
                S[k] /= S[k][2, 2]
    A, B = np.diag([1 / e, 1 / e, 1]), np.diag([e, e, 1])     # retour à la pleine taille
    S = np.array([A @ s @ B for s in S])
    S /= S[:, 2:3, 2:3]
    return S, pire


def matrice(S, k):
    """S à un rang non entier (ralenti) : interpolation entre les deux images voisines."""
    k = min(max(float(k), 0.0), len(S) - 1.0)
    a = int(np.floor(k))
    b = min(a + 1, len(S) - 1)
    M = S[a] * (1 - (k - a)) + S[b] * (k - a)
    return M / M[2, 2]


def appliquer(M, pts):
    p = np.asarray(pts, np.float64).reshape(-1, 2)
    q = np.c_[p, np.ones(len(p))] @ np.asarray(M).T
    return q[:, :2] / q[:, 2:3]


# ------------------------------------------------------------------ courbes
def _polynome(t, xy, degre, tours=12):
    """Moindres carrés robustes (poids de Huber) : quelques points faux ne tordent pas la courbe."""
    t = np.asarray(t, float)
    c, d = t.mean(), max(1e-6, np.abs(t - t.mean()).max())
    V = np.vander((t - c) / d, degre + 1)
    w = np.ones(len(t))
    for _ in range(tours):
        co = np.linalg.lstsq(V * w[:, None], xy * w[:, None], rcond=None)[0]
        r = np.linalg.norm(xy - V @ co, axis=1)
        s = max(1.5, 1.48 * np.median(r))
        w = np.sqrt(np.minimum(1.0, 1.5 * s / np.maximum(r, 1e-6)))
    return lambda u: np.vander((np.atleast_1d(np.asarray(u, float)) - c) / d, degre + 1) @ co


def _pchip(t, xy):
    """Interpolation cubique qui ne dépasse pas les points (Fritsch-Carlson), x et y à part."""
    t, xy = np.asarray(t, float), np.asarray(xy, float)
    if len(t) == 1:
        return lambda u: np.repeat(xy, len(np.atleast_1d(u)), axis=0)
    h = np.diff(t)[:, None]
    p = np.diff(xy, axis=0) / h
    m = np.zeros_like(xy)
    m[0], m[-1] = p[0], p[-1]
    for i in range(1, len(t) - 1):
        meme = p[i - 1] * p[i] > 0
        w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            m[i] = np.where(meme, (w1 + w2) / (w1 / p[i - 1] + w2 / p[i]), 0)

    def f(u):
        u = np.clip(np.atleast_1d(np.asarray(u, float)), t[0], t[-1])
        i = np.clip(np.searchsorted(t, u, side="right") - 1, 0, len(t) - 2)
        s = ((u - t[i]) / h[i, 0])[:, None]
        return ((1 + 2 * s) * (1 - s) ** 2 * xy[i] + s * (1 - s) ** 2 * h[i] * m[i]
                + s * s * (3 - 2 * s) * xy[i + 1] + s * s * (s - 1) * h[i] * m[i + 1])
    return f


def _lisser(v, sigma):
    """Moyenne pondérée (gaussienne) le long du temps, bords compris."""
    v = np.asarray(v, float)
    n = len(v)
    d = np.arange(n)[:, None] - np.arange(n)[None, :]
    P = np.exp(-0.5 * (d / float(sigma)) ** 2)
    P /= P.sum(axis=1, keepdims=True)
    return P @ v


# ------------------------------------------------------------------ une balle, une planche : un objet qui bouge
def _mesurer(images, S, k, prevu, rayon, couleur, pas):
    """Où est l'objet sur l'image k, près de l'endroit prévu : ce qui a sa couleur et qui bouge par rapport au décor.
    Renvoie (x, y, confiance de 0 à 1)."""
    R = int(round(2.6 * rayon))
    x0, y0 = int(round(prevu[0])) - R, int(round(prevu[1])) - R
    if x0 + 2 * R < 0 or y0 + 2 * R < 0 or x0 >= W or y0 >= H:
        return None
    D = np.float64([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]])
    taille = (2 * R + 1, 2 * R + 1)

    def morceau(j):                                           # l'image j ramenée dans la fenêtre de l'image k
        M = D @ S[k] @ np.linalg.inv(S[j])
        return cv2.GaussianBlur(cv2.warpPerspective(images[j], M, taille, borderMode=cv2.BORDER_REPLICATE), (0, 0), 1.6)
    ici = morceau(k)
    lab = cv2.cvtColor(ici, cv2.COLOR_RGB2LAB).astype(np.float32)
    voisins = [j for j in (k - pas, k + pas) if 0 <= j < len(images)]
    mouv = np.min([np.abs(lab - cv2.cvtColor(morceau(j), cv2.COLOR_RGB2LAB).astype(np.float32)).sum(axis=2) for j in voisins], axis=0)
    mouv = np.clip(mouv / 40.0, 0, 1)
    ecart = np.linalg.norm((lab - couleur[0]) / couleur[1], axis=2)
    teinte = np.exp(-0.5 * (ecart / 1.6) ** 2)
    yy, xx = np.mgrid[0:taille[1], 0:taille[0]]
    pres = np.exp(-0.5 * (np.hypot(xx - R, yy - R) / (1.3 * rayon)) ** 2)
    score = teinte * (0.25 + 0.75 * mouv) * pres
    plein = cv2.GaussianBlur(score.astype(np.float32), (0, 0), max(1.0, 0.45 * rayon))
    _, haut, _, (px, py) = cv2.minMaxLoc(plein)
    if haut < 0.06:
        return None
    m = score * (np.hypot(xx - px, yy - py) < 1.25 * rayon)
    s = m.sum()
    # les bords de l'image coupent l'objet : on garde alors l'endroit prévu
    cx, cy = (m * xx).sum() / s, (m * yy).sum() / s
    if not (0.5 * rayon < x0 + cx < W - 0.5 * rayon and 0.5 * rayon < y0 + cy < H - 0.5 * rayon):
        return None
    return x0 + cx, y0 + cy, float(min(1.0, haut * 1.6))


def mobile(images, S, points, rayon=36, courbe="lancer", accroche=True, pas=3):
    """La trajectoire d'un objet entre son premier et son dernier point. points : [rang d'image, x, y] (pixels de l'image).
    courbe : « lancer » (une trajectoire en l'air, d'un seul élan), « libre » (elle passe par chaque point relevé).
    Renvoie un dictionnaire : de et a (rangs), scene (n, 2) dans le décor (nan en dehors), rayon (n), vus (nombre d'images
    où l'objet a été retrouvé), trouve (n), vrai sur ces images-là."""
    pts = sorted([float(p[0]), float(p[1]), float(p[2])] + [float(p[3]) if len(p) > 3 else np.nan] for p in points)
    rangs = np.array([p[0] for p in pts])
    sc = np.array([appliquer(np.linalg.inv(matrice(S, p[0])), [p[1:3]])[0] for p in pts])
    n = len(images)
    de, a = int(np.ceil(rangs[0] - 0.05)), int(np.floor(rangs[-1] + 0.05))      # des instants arrondis au centième
    ks = np.arange(max(0, de), min(n - 1, a) + 1)

    def ajuster(t, xy):
        if courbe == "lancer" and len(t) >= 3:
            return _polynome(t, xy, min(len(t) - 1, 4 if len(t) >= 9 else 3 if len(t) >= 6 else 2))
        return _pchip(t, xy)
    f = ajuster(rangs, sc)
    r = np.array([p[3] for p in pts])                         # rayon : relevé sur certains points, sinon le même partout
    if np.isnan(r).all():
        rayons = np.full(n, float(rayon))
    else:
        rayons = np.interp(np.arange(n), rangs[~np.isnan(r)], r[~np.isnan(r)])
    vus, t2 = 0, []
    if accroche:
        # la couleur de l'objet, prise au milieu des points relevés
        tons = []
        for (k, x, y, _) in pts:
            k = int(round(k))
            if not 0 <= k < n:
                continue
            rr = max(4, int(0.45 * rayons[k]))
            c = images[k][max(0, int(y) - rr):int(y) + rr + 1, max(0, int(x) - rr):int(x) + rr + 1]
            if c.size:
                tons.append(cv2.cvtColor(c, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32))
        if tons:
            tons = np.concatenate(tons)
            couleur = (np.median(tons, axis=0), np.maximum(np.array([14, 6, 6], np.float32), 1.2 * tons.std(axis=0)))
            for tour in range(2):
                t2, xy2 = [], []
                for k in ks:
                    prevu = appliquer(S[k], f(k))[0]
                    m = _mesurer(images, S, k, prevu, rayons[k], couleur, pas)
                    if m and m[2] > 0.18:
                        t2.append(k)
                        xy2.append(appliquer(np.linalg.inv(S[k]), [m[:2]])[0])
                vus = len(t2)
                if vus < max(4, 0.35 * len(ks)):
                    break
                t2, xy2 = np.array(t2, float), np.array(xy2)
                if courbe == "lancer":
                    f = _polynome(t2, xy2, 4 if vus >= 9 else 3)
                else:                                         # libre : les mesures, lissées, et les bords relevés à la main
                    brut = np.stack([np.interp(ks, t2, xy2[:, 0]), np.interp(ks, t2, xy2[:, 1])], axis=1)
                    f = _pchip(ks, _lisser(brut, 1.1))
    scene = np.full((n, 2), np.nan)
    scene[ks] = f(ks)
    trouve = np.zeros(n, bool)                                # vu sur cette image (faux derrière quelqu'un)
    trouve[ks if not accroche else np.array(t2, int) if vus else ks[:0]] = True
    return {"de": int(ks[0]), "a": int(ks[-1]), "scene": scene, "rayon": rayons, "vus": vus, "images": len(ks), "trouve": trouve}


# ------------------------------------------------------------------ les personnes
def detourer(video, debut, n, fps=30, images=None, vue=None):
    """Le détourage des personnes sur n images (uint8, 0 à 255), avec le modèle vidéo de la série (RVM), amorcé un peu
    avant l'action pour que son masque soit stable dès la première image. Le modèle s'attache aux personnes qui remplissent
    l'image : un joueur petit, au fond, lui échappe. vue = [x0, y0, x1, y1], la zone où il se déplace, le remet au premier plan."""
    import onnxruntime as ort
    if not (os.path.exists(MODELE) and os.path.getsize(MODELE) > 1e6):
        os.makedirs(os.path.dirname(MODELE), exist_ok=True)
        subprocess.run(["curl", "-sSL", "-A", "Mozilla/5.0", "-o", MODELE, ADRESSE], check=True)
    avant = min(CHAUFFE, int(round(debut * fps)))
    tout = lire(video, debut - avant / float(fps), n + avant, fps) if avant else (images if images is not None else lire(video, debut, n, fps))
    o = ort.SessionOptions()
    o.intra_op_num_threads = os.cpu_count() or 2
    ses = ort.InferenceSession(MODELE, o, providers=["CPUExecutionProvider"])
    x0, y0, x1, y1 = [int(round(v)) for v in vue] if vue else (0, 0, W, H)
    if vue:                                                   # des côtés multiples de 16, dans l'image
        l, h = min(1072, max(128, 16 * int(round((x1 - x0) / 16.0)))), min(H, max(128, 16 * int(round((y1 - y0) / 16.0))))
        x0, y0 = min(max(0, x0), W - l), min(max(0, y0), H - h)
        x1, y1 = x0 + l, y0 + h
    ratio = min(1.0, 512.0 / max(x1 - x0, y1 - y0)) if vue else 0.25
    rec, sortie = [np.zeros([1, 1, 1, 1], np.float32)] * 4, []
    for f in tout:
        x = np.transpose(f[y0:y1, x0:x1].astype(np.float32) / 255.0, (2, 0, 1))[None]
        _, a, *rec = ses.run(None, {"src": x, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3],
                                    "downsample_ratio": np.array([ratio], np.float32)})
        m = np.zeros((H, W), np.uint8)
        m[y0:y1, x0:x1] = (np.clip((a[0, 0] - 0.06) / 0.88, 0, 1) * 255).astype(np.uint8)
        sortie.append(m)
    return np.array(sortie[avant:avant + n])


class _Porteur:
    """Porte une étiquette d'une image à sa voisine en suivant le mouvement (flot optique, à demi-taille) : « lui » (1) et
    « les autres » (2) restent séparés quand deux silhouettes se touchent ou se croisent."""

    def __init__(self, images):
        self.A, self.g, self.f = images, {}, {}
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        y, x = np.mgrid[0:H // 2, 0:W // 2].astype(np.float32)
        self.grille = np.dstack([x, y])

    def gris(self, k):
        if k not in self.g:
            self.g[k] = cv2.resize(cv2.cvtColor(self.A[k], cv2.COLOR_RGB2GRAY), (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        return self.g[k]

    def __call__(self, etq, k, j):
        """L'étiquette de l'image k, portée sur l'image j."""
        if (j, k) not in self.f:                              # un seul flot gardé en mémoire : le suivi avance pas à pas
            self.f = {(j, k): self.dis.calc(self.gris(j), self.gris(k), None)}
            self.g = {i: v for i, v in self.g.items() if abs(i - j) <= 1}
        return cv2.remap(etq, self.grille + self.f[(j, k)], None, cv2.INTER_NEAREST, borderValue=0)


def _pas(porteur, etq, k, j, masque):
    """Les étiquettes de l'image j : ce que le mouvement apporte, rendu à chaque silhouette. Une silhouette isolée est toute
    à l'un ou toute à l'autre ; deux silhouettes collées se partagent au plus près de ce que le mouvement a apporté."""
    dedans = (cv2.resize(masque, (W // 2, H // 2), interpolation=cv2.INTER_AREA) > 110).astype(np.uint8)
    apport = porteur(etq, k, j) * dedans
    if not (apport == 1).any():
        return np.where(dedans > 0, 2, 0).astype(np.uint8)
    loin = [cv2.distanceTransform((apport != v).astype(np.uint8), cv2.DIST_L2, 3) if (apport == v).any() else np.full(dedans.shape, 1e6, np.float32)
            for v in (1, 2)]
    lui = ((loin[0] <= loin[1]) & (dedans > 0)).astype(np.uint8)
    nb, lab, st, _ = cv2.connectedComponentsWithStats(dedans, connectivity=8)
    un, deux = [np.bincount(lab[apport == v], minlength=nb).astype(float) for v in (1, 2)]
    for c in range(1, nb):
        # quelqu'un qui arrive, ou un autre qui n'a de lui que des miettes
        if un[c] + deux[c] < 0.10 * st[c, cv2.CC_STAT_AREA] or (un[c] < 0.08 * un.sum() and deux[c] > un[c]):
            lui[lab == c] = 0
        elif deux[c] < 0.12 * un[c]:
            lui[lab == c] = 1
    # les miettes laissées par le mouvement au bord de l'un repartent à l'autre
    net = cv2.morphologyEx(lui, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    nb, lab, st, _ = cv2.connectedComponentsWithStats(net, connectivity=8)
    if nb > 1:
        gros = st[1:, cv2.CC_STAT_AREA].max()
        net = np.isin(lab, [c for c in range(1, nb) if st[c, cv2.CC_STAT_AREA] > 0.06 * gros]).astype(np.uint8)
    return np.where(net > 0, 1, np.where(dedans > 0, 2, 0)).astype(np.uint8)


def joueur(masques, S, clics, point="pieds", images=None):
    """Un joueur suivi d'image en image par son détourage, depuis un clic [rang, x, y], ou plusieurs quand quelqu'un le cache
    en passant devant lui (un clic avant, un clic après). Renvoie : sol et pied (n, 2), l'endroit où il touche le sol, dans le
    décor ; haut et large (n), sa taille en pixels ; seul (n, H, W), son détourage à lui ; vu (n), faux quand il est sorti ou
    caché. point : « pieds » (défaut) ou « tete », ce que suit sa trace."""
    n = len(masques)
    clics = sorted([clics] if np.isscalar(clics[0]) else clics, key=lambda c: c[0])
    porteur = _Porteur(images)
    seul = np.zeros((n, H, W), np.uint8)
    base, sommet = np.full((n, 2), np.nan), np.full((n, 2), np.nan)
    haut, large, vu = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, bool)
    proche = np.full(n, 10 ** 6)                              # à combien d'images du clic qui l'a donnée

    def noter(k, etq, aire, ecart):
        """Range sa silhouette sur l'image k. Ses mesures ne comptent que s'il est visible à plus de moitié."""
        loin = [cv2.distanceTransform((etq != v).astype(np.uint8), cv2.DIST_L2, 3) if (etq == v).any() else np.full(etq.shape, 1e4, np.float32)
                for v in (1, 2)]
        porte = np.clip((loin[1] - loin[0]) / 2.0 + 0.5, 0, 1) * (loin[0] < 5)       # le bord vient du détourage, le partage d'ici
        seul[k] = (masques[k] * cv2.resize(porte.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)).astype(np.uint8)
        proche[k], vu[k] = ecart, False
        m = cv2.resize((etq == 1).astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST) > 0
        m = m & (masques[k] > 110)
        if m.sum() < 0.5 * aire or m.sum() < 400:
            return
        ys, xs = np.where(m)
        y0, y1 = np.percentile(ys, 0.5), np.percentile(ys, 99.6)
        bas, tete = ys > y1 - 0.075 * (y1 - y0), ys < y0 + 0.10 * (y1 - y0)
        base[k] = (0.5 * (np.percentile(xs[bas], 3) + np.percentile(xs[bas], 97)), y1)
        sommet[k] = (xs[tete].mean(), y0)
        haut[k], vu[k] = y1 - y0, True
        large[k] = np.percentile(xs, 97) - np.percentile(xs, 3)
    for c in clics:
        k0 = int(round(min(max(c[0], 0), n - 1)))
        dedans = (cv2.resize(masques[k0], (W // 2, H // 2), interpolation=cv2.INTER_AREA) > 110).astype(np.uint8)
        nb, lab, st, _ = cv2.connectedComponentsWithStats(dedans, connectivity=8)
        if nb < 2:
            sys.exit("joueur : personne sur l'image du clic (rang %d)" % k0)
        x, y = int(min(max(c[1], 0), W - 1)) // 2, int(min(max(c[2], 0), H - 1)) // 2
        v = lab[y, x]
        if v == 0:                                            # à côté : la silhouette la plus proche
            d = [np.sqrt(((np.argwhere(lab == i) - (y, x)) ** 2).sum(axis=1).min()) if st[i, cv2.CC_STAT_AREA] > 220 else 1e9 for i in range(1, nb)]
            v = 1 + int(np.argmin(d))
            if min(d) > 20:
                sys.exit("joueur : personne sous le clic (rang %d, %d, %d), la silhouette la plus proche est à %d pixels. Un joueur petit "
                         "ou au fond demande une « vue » serrée autour de lui" % (k0, c[1], c[2], 2 * min(d)))
        depart = np.where(lab == v, 1, np.where(lab > 0, 2, 0)).astype(np.uint8)
        aire0 = 4.0 * (depart == 1).sum()
        if proche[k0] > 0:
            noter(k0, depart, aire0, 0)
        for sens in (1, -1):
            etq, aire, k = depart, aire0, k0
            while 0 <= k + sens < n:
                etq = _pas(porteur, etq, k, k + sens, masques[k + sens])
                k += sens
                a = 4.0 * (etq == 1).sum()
                if a < 0.02 * aire or abs(k - k0) >= proche[k]:             # caché ou sorti, ou un autre clic est plus près
                    break
                if a > 0.7 * aire:
                    aire = 0.7 * aire + 0.3 * a
                noter(k, etq, aire, abs(k - k0))
    ks = np.where(vu)[0]
    if len(ks) == 0:
        sys.exit("joueur : silhouette trop petite sous le clic, resserrer la « vue » autour de lui")
    sc = np.array([appliquer(np.linalg.inv(S[k]), [base[k]])[0] for k in ks])
    so = np.array([appliquer(np.linalg.inv(S[k]), [sommet[k]])[0] for k in ks])
    tous = np.arange(n)

    def suite(v, sigma):                                      # médiane sur cinq images, puis lissage ; trous comblés
        v = np.asarray(v, float).reshape(len(ks), -1)
        med = np.array([np.median(v[max(0, i - 2):i + 3], axis=0) for i in range(len(ks))])
        plein = np.stack([np.interp(tous, ks, med[:, j]) for j in range(med.shape[1])], axis=1)
        return _lisser(plein, sigma)
    return {"scene": suite(sc if point != "tete" else so, 1.3), "sol": suite(sc, 2.2), "pied": suite(sc, 0.5), "haut": suite(haut[ks], 3.0)[:, 0],
            "large": suite(large[ks], 3.0)[:, 0], "seul": seul, "vu": vu}


# ------------------------------------------------------------------ planches
def _texte(im, s, x, y, taille=0.6, c=(255, 230, 60)):
    cv2.putText(im, s, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, taille, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(im, s, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, taille, c, 1, cv2.LINE_AA)


def mosaique(vues, colonnes):
    while len(vues) % colonnes:
        vues.append(np.zeros_like(vues[0]))
    return np.vstack([np.hstack(vues[i:i + colonnes]) for i in range(0, len(vues), colonnes)])


def planche(video, debut, fin, pas, cadre, colonnes, sortie, fps=30):
    n = int(round((fin - debut) * fps)) + 1
    A = lire(video, debut, n, fps)
    x0, y0, x1, y1 = cadre
    vues = []
    ks = list(range(0, len(A), pas))
    larg = min(1.0, 1960.0 / colonnes / (x1 - x0))
    maille = next(m for m in (10, 20, 50, 100, 200) if m * larg >= 34)
    for k in ks:
        im = cv2.resize(A[k][y0:y1, x0:x1], None, fx=larg, fy=larg, interpolation=cv2.INTER_AREA if larg < 1 else cv2.INTER_CUBIC).copy()
        for g in range((x0 // maille + 1) * maille, x1, maille):
            gros = g % (5 * maille) == 0
            cv2.line(im, (int((g - x0) * larg), 0), (int((g - x0) * larg), im.shape[0]), (255, 230, 60) if gros else (190, 190, 190), 1)
            if gros or (x1 - x0) / maille < 14:
                _texte(im, str(g), (g - x0) * larg + 2, im.shape[0] - 6, 0.42)
        for g in range((y0 // maille + 1) * maille, y1, maille):
            gros = g % (5 * maille) == 0
            cv2.line(im, (0, int((g - y0) * larg)), (im.shape[1], int((g - y0) * larg)), (255, 230, 60) if gros else (190, 190, 190), 1)
            if gros or (y1 - y0) / maille < 14:
                _texte(im, str(g), 2, (g - y0) * larg - 3, 0.42)
        _texte(im, "%.3f s" % (debut + k / float(fps)), 8, 22, 0.62, (120, 255, 140))
        vues.append(im)
    out = mosaique(vues, colonnes)
    cv2.imwrite(sortie, cv2.cvtColor(out, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("%s : %d images, grille de %d px" % (sortie, len(ks), maille))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="quoi", required=True)
    a = sp.add_parser("planche", help="images de l'action, avec une grille en pixels, pour y lire les positions")
    a.add_argument("video")
    a.add_argument("--debut", type=float, required=True)
    a.add_argument("--fin", type=float, required=True)
    a.add_argument("--pas", type=int, default=4)
    a.add_argument("--fps", type=float, default=30)
    a.add_argument("--cadre", type=int, nargs=4, default=[0, 0, W, H])
    a.add_argument("--colonnes", type=int, default=5)
    a.add_argument("-o", default="planche.jpg")
    b = sp.add_parser("verifier", help="le suivi d'un plan de palette, dessiné sur les images")
    b.add_argument("plan")
    b.add_argument("--effet", type=int, default=0, help="rang de la palette dans le plan (0 : la première)")
    b.add_argument("--pas", type=int, default=3)
    b.add_argument("--cadre", type=int, nargs=4, default=[0, 0, W, H])
    b.add_argument("--colonnes", type=int, default=6)
    b.add_argument("-o", default="suivi.jpg")
    o = p.parse_args()
    if o.quoi == "planche":
        planche(o.video, o.debut, o.fin, o.pas, o.cadre, o.colonnes, o.o, o.fps)
        return
    import palette
    plan = json.load(open(o.plan, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(o.plan))
    src = plan["source"] if os.path.isabs(plan["source"]) else os.path.join(base, plan["source"])
    e = [x for x in plan["effets"] if x["type"] == "palette"][o.effet]
    if e.get("rush"):
        e["rush"]["fichier"] = os.path.join(base, e["rush"]["fichier"])
    palette.verifier(e, src, o.pas, o.colonnes, o.o, o.cadre)


if __name__ == "__main__":
    main()
