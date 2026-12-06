"""plaques locales, cache du ballon réel et sprite prémultiplié, image par image"""
import cv2, numpy as np, json, sys, pickle, warnings
sys.path.insert(0, "."); from base import *
warnings.filterwarnings("ignore")
B = json.load(open("ball_ref.json")); XR = {int(k): v for k, v in B["xr"].items()}; YR = {int(k): v for k, v in B["yr"].items()}
def smooth(x, a, b): return np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
R = 46                                   # demi-côté de la vignette
out = {}
for i in range(89, 118):
    C, n = plaque(i)
    F = fr(i).astype(np.float32)
    cx, cy = from_ref(i, (XR[i], YR[i]))
    for it in range(3):
        x0, y0 = int(round(cx)) - R, int(round(cy)) - R
        ys, xs = np.mgrid[y0:y0 + 2 * R, x0:x0 + 2 * R]
        inside = (ys >= 0) & (ys < H) & (xs >= 0) & (xs < W)
        yc, xc = np.clip(ys, 0, H - 1), np.clip(xs, 0, W - 1)
        f = F[yc, xc]; c = np.nan_to_num(C[yc, xc], nan=0.0); nn = n[yc, xc]
        d = np.sqrt(((f - c) ** 2).sum(2))
        d = cv2.GaussianBlur(d, (0, 0), 0.8)
        a = smooth(d, 16, 46)
        rr = np.hypot(xs - cx, (ys - cy) * 0.86)        # un peu de marge en vertical (flou de bougé)
        a = a * (1 - smooth(rr, 27.5, 32.5))
        a[~inside | (nn < 3)] = 0
        if i >= 94 and a.sum() > 300:
            m = a > 0.5
            cx2, cy2 = float(xs[m].mean()), float(ys[m].mean())
            if abs(cx2 - cx) + abs(cy2 - cy) < 0.3: cx, cy = cx2, cy2; break
            cx, cy = cx2, cy2
        else: break
    # coeur plein : on bouche les trous du cache
    m = (a > 0.5).astype(np.uint8)
    hull = np.zeros_like(m)
    cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if cnt:
        big = max(cnt, key=cv2.contourArea); cv2.drawContours(hull, [cv2.convexHull(big)], -1, 1, -1)
        core = cv2.erode(hull, np.ones((5, 5), np.uint8)).astype(np.float32)
        core = cv2.GaussianBlur(core, (0, 0), 1.0)
        a = np.maximum(a, core) * cv2.GaussianBlur(cv2.dilate(hull, np.ones((7, 7), np.uint8)).astype(np.float32), (0, 0), 1.0)
    area = float(a.sum()); wbox = int((a > 0.5).any(0).sum()); hbox = int((a > 0.5).any(1).sum())
    pm = f - (1 - a[..., None]) * c                    # sprite prémultiplié
    out[i] = dict(cx=cx, cy=cy, x0=x0, y0=y0, a=a.astype(np.float32), pm=pm.astype(np.float32), fg=f.astype(np.float32), n=nn)
    print(i, "centre %.1f %.1f  largeur %d hauteur %d aire %.0f" % (cx, cy, wbox, hbox, area), "réf %.1f %.1f" % to_ref(i, (cx, cy)))
pickle.dump(out, open("mattes.pkl", "wb"))
# planche : sprite sur gris + cache
cells = []
for i in range(92, 118):
    o = out[i]; a = o["a"][..., None]
    g = np.full((2 * R, 2 * R, 3), 128, np.float32)
    comp = np.clip(o["pm"] + (1 - a) * g, 0, 255).astype(np.uint8)
    al = np.repeat((a * 255).astype(np.uint8), 3, axis=2)
    orig = np.clip(o["fg"], 0, 255).astype(np.uint8)
    c = np.vstack([orig, comp, al]); c = cv2.resize(c, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    cv2.putText(c, str(i), (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
S = np.vstack([np.hstack(cells[:13]), np.hstack(cells[13:])]); cv2.imwrite("mattes.jpg", S, [cv2.IMWRITE_JPEG_QUALITY, 92]); print(S.shape)
