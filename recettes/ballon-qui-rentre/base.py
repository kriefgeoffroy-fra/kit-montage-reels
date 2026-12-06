import cv2, numpy as np, json
A = np.load("F_all.npy"); I0 = 40
def fr(i): return A[i - I0]
T = {int(k): np.array(v) for k, v in json.load(open("T.json")).items()}
def h3(M): return np.vstack([M, [0, 0, 1]])
def rel(j, i):
    """image j -> image i (2x3)"""
    return (h3(T[i]) @ np.linalg.inv(h3(T[j])))[:2]
def to_ref(i, p):
    M = np.linalg.inv(h3(T[i])); x, y = p; v = M @ [x, y, 1]; return float(v[0]), float(v[1])
def from_ref(i, p):
    x, y = p; v = T[i] @ [x, y, 1]; return float(v[0]), float(v[1])
H, W = 1920, 1080
def plaque(i, voisins=(-5, -4, -3, -2, 2, 3, 4, 5)):
    """fond sans ballon pour l'image i : médiane des images voisines recalées"""
    L = []; V = []
    for d in voisins:
        j = i + d
        if j not in T or j - I0 < 0 or j - I0 >= len(A): continue
        M = rel(j, i)
        w = cv2.warpAffine(fr(j), M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        v = cv2.warpAffine(np.full((H, W), 255, np.uint8), M, (W, H), flags=cv2.INTER_NEAREST, borderValue=0)
        L.append(w.astype(np.float32)); V.append(v > 0)
    L = np.array(L); V = np.array(V)
    L[~V] = np.nan
    med = np.nanmedian(L, axis=0)
    n = V.sum(0)
    return med, n
