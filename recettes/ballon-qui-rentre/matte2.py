"""cache propre du ballon : différence avec la plaque, sans les zones sombres, puis ellipse ajustée"""
import cv2, numpy as np, json, sys, pickle, warnings
sys.path.insert(0, "."); from base import *
warnings.filterwarnings("ignore")
B = json.load(open("ball_ref.json")); XR = {int(k): v for k, v in B["xr"].items()}; YR = {int(k): v for k, v in B["yr"].items()}
old = pickle.load(open("mattes.pkl", "rb"))
def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
R = 46
out = {}
for i in range(89, 118):
    C, n = plaque(i)
    F = fr(i).astype(np.float32)
    cx, cy = old[i]["cx"], old[i]["cy"]
    x0, y0 = int(round(cx)) - R, int(round(cy)) - R
    ys, xs = np.mgrid[y0:y0 + 2 * R, x0:x0 + 2 * R]
    inside = (ys >= 0) & (ys < H) & (xs >= 0) & (xs < W)
    yc, xc = np.clip(ys, 0, H - 1), np.clip(xs, 0, W - 1)
    f = F[yc, xc]; c = np.nan_to_num(C[yc, xc], nan=0.0); nn = n[yc, xc]
    d = np.sqrt(((f - c) ** 2).sum(2)); d = cv2.GaussianBlur(d, (0, 0), 0.8)
    red = cv2.GaussianBlur(f[..., 2], (0, 0), 0.8)            # canal rouge (BGR)
    a = smooth(d, 16, 46) * smooth(red, 82, 118)
    rr = np.hypot(xs - cx, (ys - cy) * 0.86)
    a = a * (1 - smooth(rr, 28.5, 33.5)); a[~inside | (nn < 3)] = 0
    e = None
    m = (a > 0.5).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if cnt and i >= 93:
        big = max(cnt, key=cv2.contourArea)
        hull = cv2.convexHull(big)
        if len(hull) >= 5:
            (ex, ey), (d1, d2), ang = cv2.fitEllipse(hull)
            e = dict(cx=x0 + ex, cy=y0 + ey, d1=d1, d2=d2, ang=ang)
    out[i] = dict(x0=x0, y0=y0, a=a.astype(np.float32), f=f, c=c, e=e, n=nn)
    if e: print(i, "ellipse centre %.1f %.1f axes %.1f x %.1f angle %.0f | réf %.1f %.1f" % (e["cx"], e["cy"], e["d1"], e["d2"], e["ang"], *to_ref(i, (e["cx"], e["cy"]))))
pickle.dump(out, open("mattes2.pkl", "wb"))
cells = []
for i in range(93, 118):
    o = out[i]; c = np.clip(o["f"], 0, 255).astype(np.uint8).copy()
    c = cv2.resize(c, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    e = o["e"]
    if e: cv2.ellipse(c, (((e["cx"] - o["x0"]) * 3, (e["cy"] - o["y0"]) * 3), (e["d1"] * 3, e["d2"] * 3), e["ang"]), (0, 255, 0), 1, cv2.LINE_AA)
    cv2.putText(c, str(i), (4, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA); cells.append(c)
while len(cells) % 9: cells.append(np.zeros_like(cells[0]))
S = np.vstack([np.hstack(cells[k:k + 9]) for k in range(0, len(cells), 9)]); cv2.imwrite("ellipses.jpg", S, [cv2.IMWRITE_JPEG_QUALITY, 90]); print(S.shape)
