"""Le ballon rentre, vu en plan large.
On efface le vrai ballon (plaque faite des images voisines recalées), on le repose décalé de quelques dizaines de pixels :
il arrive sur l'arrière de l'arceau, passe derrière l'arc avant et dans le filet, le filet l'épouse puis se détend.
Tout est défini dans le repère de l'image 110 (T.json), puis ramené dans chaque image."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import cv2, numpy as np, json, sys, pickle, warnings
sys.path.insert(0, f"{TRAVAIL}/vfx"); from base import *
warnings.filterwarnings("ignore")
M2 = pickle.load(open(f"{TRAVAIL}/vfx/mattes2.pkl", "rb"))
B = json.load(open(f"{TRAVAIL}/vfx/ball_ref.json")); XRf = {int(k): v for k, v in B["xr"].items()}; YRf = {int(k): v for k, v in B["yr"].items()}
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
RC = (868.5, 551.5); VB = 79.0
SH = {i: -50.0 for i in range(86, 103)}
SH.update({103: -50.5, 104: -51, 105: -47, 106: -43, 107: -39, 108: -35, 109: -30, 110: -25, 111: -20, 112: -15, 113: -10, 114: -5})
SPRITE_SRC = {i: 95 for i in range(86, 94)}
LIQ = ()
PREMIER, DERNIER = 90, 114
# ---------------------------------------------------------------- ellipses du ballon (régularisées)
E = {i: dict(M2[i]["e"]) for i in range(93, 118)}
def _interp(i, a, b, k): t = (i - a) / (b - a); return E[a][k] * (1 - t) + E[b][k] * t
for i in (102, 103, 104): E[i]["d1"], E[i]["d2"], E[i]["ang"] = _interp(i, 101, 105, "d1"), _interp(i, 101, 105, "d2"), 15.0
E[112]["d1"], E[112]["d2"], E[112]["ang"] = 52.5, 56.5, 10.0
def centre_reel(i):
    if i in E and i >= 94: return E[i]["cx"], E[i]["cy"]
    return from_ref(i, (XRf[i], YRf[i]))
def faux_ref(i):
    xr, yr = to_ref(i, centre_reel(i)); return xr + SH[i], yr
def vitesse(i):
    """vitesse du ballon dans l'image (px par image)"""
    a, b = centre_reel(max(i - 1, 87)), centre_reel(min(i + 1, 117)); n = min(i + 1, 117) - max(i - 1, 87)
    return (b[0] - a[0]) / n, (b[1] - a[1]) / n
_d1 = {i: min(E[i]["d1"], E[i]["d2"]) for i in E}
DIAM = {i: float(np.median([_d1[j] for j in (i - 1, i, i + 1) if j in _d1])) for i in E}
EXPO = 0.22                                # part de l'intervalle entre deux images pendant laquelle le capteur est exposé
def disque_file(shape, x0, y0, cx, cy, D, Bl, th, mode):
    """disque de diamètre D filé sur la longueur Bl dans la direction th : union (tout ce que le ballon a touché)
    ou intersection (ce qu'il a couvert pendant toute la pose)"""
    h, w = shape; k = 4
    px, py = (cx - x0) * k, (cy - y0) * k; ux, uy = np.cos(th) * Bl / 2 * k, np.sin(th) * Bl / 2 * k
    r = max(1, int(round(D * k / 2)))
    if mode == "union":
        acc = np.zeros((h * k, w * k), np.float32); n = max(2, int(np.ceil(Bl)) + 1)
        for t in np.linspace(-1, 1, n):
            m = np.zeros((h * k, w * k), np.uint8); cv2.circle(m, (int(round(px + t * ux)), int(round(py + t * uy))), r, 255, -1, cv2.LINE_AA); acc += m
        big = acc / n / 255.0                # moyenne des positions : c'est exactement le flou de bougé
    else:
        m1 = np.zeros((h * k, w * k), np.uint8); m2 = np.zeros((h * k, w * k), np.uint8)
        cv2.circle(m1, (int(round(px - ux)), int(round(py - uy))), r, 255, -1, cv2.LINE_AA); cv2.circle(m2, (int(round(px + ux)), int(round(py + uy))), r, 255, -1, cv2.LINE_AA)
        big = np.minimum(m1, m2).astype(np.float32) / 255.0
    return cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
_cal = {int(k): v for k, v in json.load(open(f"{TRAVAIL}/vfx/calib.json")).items()}
def _med(i, k): return float(np.median([_cal[j][k] for j in (i - 1, i, i + 1) if j in _cal]))
SPR = {}
def sprite(i):
    """sprite du ballon de l'image i : disque adouci (réglé pour redonner l'image d'origine une fois reposé sur la plaque),
    pixels réels au coeur, couleur du ballon prolongée sur le bord"""
    if i in SPR: return SPR[i]
    o, e = M2[i], E[i]; f, c = o["f"], o["c"]; x0, y0 = o["x0"], o["y0"]; sh = f.shape[:2]
    j = min(max(i, 94), 114); D = DIAM[i] + _med(j, 1); sig = _med(j, 3)
    a = cv2.GaussianBlur(disque_file(sh, x0, y0, e["cx"], e["cy"], D, 0.0, 0.0, "union"), (0, 0), sig)
    core = cv2.GaussianBlur(disque_file(sh, x0, y0, e["cx"], e["cy"], D - 7.0 - 2 * sig, 0.0, 0.0, "inter"), (0, 0), 1.2); core = smooth(core, 0.5, 0.97)
    ws = cv2.GaussianBlur(core, (0, 0), 4.0); fgx = cv2.GaussianBlur(f * core[..., None], (0, 0), 4.0) / np.maximum(ws, 1e-3)[..., None]
    fgc = core[..., None] * f + (1 - core[..., None]) * fgx
    vx, vy = vitesse(i)
    er = cv2.GaussianBlur(disque_file(sh, x0, y0, e["cx"], e["cy"], DIAM[i] + 14.0, 0.2 * float(np.hypot(vx, vy)), float(np.arctan2(vy, vx)), "union"), (0, 0), 2.0); er = smooth(er, 0.02, 0.5)
    SPR[i] = dict(x0=x0, y0=y0, a=a, pm=a[..., None] * fgc, er=er, c=c, n=o["n"], e=e, D=D, sig=sig)
    return SPR[i]
# ---------------------------------------------------------------- filet
def hw(v): return 43.0 - 0.30 * np.clip(v, 0, VB)
def xc(v): return 1.5 * np.clip(v, 0, VB) / VB
ETIRE = {104: 1.0, 105: 1.02, 106: 1.06, 107: 1.12, 108: 0.92, 109: 0.86, 110: 0.93, 111: 1.035, 112: 1.01, 113: 0.995}
BALANCE = {108: -3.0, 109: -5.0, 110: -2.0, 111: 2.5, 112: 1.5, 113: -0.8}
EVASE = {108: 0.08, 109: 0.13, 110: 0.06, 111: -0.03, 112: 0.0}
def deforme(i, u, v):
    if i not in ETIRE: return u, v
    m = ETIRE[i]; att = smooth(v, 4, 26)
    mv = 1 + (m - 1) * smooth(v, 0, 30); vs = v / mv
    k = np.ones_like(u); dec = np.zeros_like(u)
    if i in (105, 106, 107):
        bu, bv = faux_ref(i); bu -= RC[0]; bv -= RC[1]; ry, rx = 27.5, 25.7
        dv = np.clip((v - bv) / (ry + 4), -1, 1); corde = (rx + 2.5) * np.sqrt(1 - dv ** 2)
        g0, d0 = xc(vs) - hw(vs), xc(vs) + hw(vs)
        dedans = (np.abs(v - bv) < ry + 4) & (v < VB * mv + 3)
        g = np.where(dedans, np.minimum(g0, bu - corde), g0); d = np.where(dedans, np.maximum(d0, bu + corde), d0)
        k = (d - g) / (2 * hw(vs)); dec = (d + g) / 2 - xc(vs)
        k = cv2.GaussianBlur(k.astype(np.float32), (1, 9), 0, sigmaY=2.0); dec = cv2.GaussianBlur(dec.astype(np.float32), (1, 9), 0, sigmaY=2.0)
    k = k * (1 + EVASE.get(i, 0.0) * smooth(v, 30, VB * mv))
    dec = dec + BALANCE.get(i, 0.0) * (np.clip(v, 0, VB * mv) / (VB * mv)) ** 1.5
    us = xc(vs) + (u - xc(vs) - dec * att) / (1 + (k - 1) * att)
    return us, vs
def poser(dst, sp, dx, dy, occ=None):
    Mt = np.float32([[1, 0, sp["x0"] + dx], [0, 1, sp["y0"] + dy]])
    A = np.clip(cv2.warpAffine(sp["a"], Mt, (W, H), flags=cv2.INTER_CUBIC, borderValue=0), 0, 1)
    P = cv2.warpAffine(sp["pm"], Mt, (W, H), flags=cv2.INTER_CUBIC, borderValue=0)
    if occ is not None: A = A * (1 - occ); P = P * (1 - occ[..., None])
    return P + (1 - A[..., None]) * dst, A
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
def image(i, F8):
    """F8 : image i (BGR uint8) -> image corrigée"""
    if i < PREMIER or i > DERNIER: return F8
    F = F8.astype(np.float32)
    if i in LIQ:
        cx, cy = centre_reel(i); dxy = T[i][:, :2] @ np.array([SH[i], 0.0])
        wgt = np.exp(-(((_xx - cx - dxy[0] / 2) ** 2 + (_yy - cy) ** 2) / (2 * 70.0 ** 2)) ** 2).astype(np.float32)
        out = cv2.remap(F, _xx - np.float32(dxy[0]) * wgt, _yy - np.float32(dxy[1]) * wgt, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return np.clip(out, 0, 255).astype(np.uint8)
    G = F.copy()
    if i >= 93:
        s = sprite(i); x0, y0 = s["x0"], s["y0"]; R2 = s["a"].shape[0]
        ys, xs = slice(max(0, y0), min(H, y0 + R2)), slice(max(0, x0), min(W, x0 + R2))
        cut = (slice(ys.start - y0, ys.stop - y0), slice(xs.start - x0, xs.stop - x0))
        er = (s["er"][cut] * (s["n"][cut] >= 3))[..., None]
        G[ys, xs] = er * s["c"][cut] + (1 - er) * G[ys, xs]
    else:
        C, n = plaque(i, voisins=(2, 3, 4, 5, 6)); cx, cy = centre_reel(i)
        er = (1 - smooth(np.hypot((_xx - cx) / 40.0, (_yy - cy) / 44.0), 0.9, 1.1)) * (n >= 3)
        G = er[..., None] * np.nan_to_num(C, nan=0.0) + (1 - er[..., None]) * G
    sp = sprite(SPRITE_SRC.get(i, i))
    fx, fy = from_ref(i, faux_ref(i)); dx, dy = fx - sp["e"]["cx"], fy - sp["e"]["cy"]
    if not (101 <= i <= 113):
        out, _ = poser(G, sp, dx, dy); return np.clip(out, 0, 255).astype(np.uint8)
    bx0, by0, bx1, by1 = 770, 500, 980, 690
    yy, xx = _yy[by0:by1, bx0:bx1], _xx[by0:by1, bx0:bx1]
    Mi = np.linalg.inv(h3(T[i]))
    u = Mi[0, 0] * xx + Mi[0, 1] * yy + Mi[0, 2] - RC[0]; v = Mi[1, 0] * xx + Mi[1, 1] * yy + Mi[1, 2] - RC[1]
    g = G[by0:by1, bx0:bx1]
    k = 91; pad = cv2.copyMakeBorder(g, 0, 0, k // 2, k // 2, cv2.BORDER_REFLECT)
    Wl = np.median(np.lib.stride_tricks.sliding_window_view(pad, k, axis=1), axis=3).astype(np.float32)
    Sc = np.array([228, 240, 250], np.float32)
    aN = np.clip(((g - Wl) * (Sc - Wl)).sum(2) / np.maximum(((Sc - Wl) ** 2).sum(2), 400.0), 0, 1)
    rouge = smooth(g[..., 2] - g[..., 1], 80, 100) * (1 - smooth(g[..., 1], 150, 175))
    dans = (1 - smooth(np.abs(u - xc(v)) - hw(v), 3, 8)) * smooth(v, -5.5, -2.5) * (1 - smooth(v, VB + 6, VB + 12)) * (1 - rouge)
    aN = aN * dans
    base = dans[..., None] * Wl + (1 - dans[..., None]) * g
    repos = aN[..., None] * Sc + (1 - aN[..., None]) * base
    us, vs = deforme(i, u, v); Tm = T[i]
    mx = (Tm[0, 0] * (us + RC[0]) + Tm[0, 1] * (vs + RC[1]) + Tm[0, 2] - bx0).astype(np.float32)
    my = (Tm[1, 0] * (us + RC[0]) + Tm[1, 1] * (vs + RC[1]) + Tm[1, 2] - by0).astype(np.float32)
    aw = np.clip(cv2.remap(aN, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0), 0, 1)
    xa = np.array([-45.5, -38.5, -30.5, -20.5, -10.5, 9.5, 29.5, 39.5, 49.5]); ya = np.array([0.5, -3.0, -5.0, -6.3, -6.9, -6.9, -6.3, -5.7, -5.0])
    arc = (1 - smooth(np.abs(v - np.interp(u, xa, ya) - 0.6), 1.2, 2.6)) * (np.abs(u) < 50) * smooth(g[..., 2] - g[..., 1], 45, 80)
    full = G.copy(); full[by0:by1, bx0:bx1] = base
    occ = np.zeros((H, W), np.float32); occ[by0:by1, bx0:bx1] = arc
    X, Ab = poser(full, sp, dx, dy, occ=occ)
    Xz = X[by0:by1, bx0:bx1]; kb = 1 - 0.22 * Ab[by0:by1, bx0:bx1]
    Xz = (aw * kb)[..., None] * Sc + (1 - (aw * kb)[..., None]) * Xz
    X[by0:by1, bx0:bx1] = g + (Xz - repos)                  # on n'ajoute que la différence : là où rien ne change, l'image reste intacte
    return np.clip(X, 0, 255).astype(np.uint8)
if __name__ == "__main__":
    res = {i: image(i, fr(i)) for i in range(86, 120)}
    pickle.dump(res, open(f"{TRAVAIL}/vfx/resultat.pkl", "wb"))
    def cell(img, i, x0, y0, w, h, s):
        c = cv2.resize(img[y0:y0 + h, x0:x0 + w], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        cv2.putText(c, str(i), (6, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2, cv2.LINE_AA); return c
    for name, rng in (("A", range(100, 106)), ("B", range(106, 112))):
        rows = []
        for i in rng:
            x0 = int(from_ref(i, RC)[0]) - 95; y0 = int(from_ref(i, RC)[1]) - 80
            rows.append(cell(res[i], i, x0, y0, 190, 260, 3))
        cv2.imwrite(f"{TRAVAIL}/vfx/comp_{name}.jpg", np.hstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])
    # vue large : moitié haute de l'image, toutes les images
    cells = []
    for i in range(89, 117):
        c = cv2.resize(res[i][0:1250, 560:1080], None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)
        cv2.putText(c, str(i), (4, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
    cv2.imwrite(f"{TRAVAIL}/vfx/large.jpg", np.vstack([np.hstack(cells[:14]), np.hstack(cells[14:])]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print("ok")
