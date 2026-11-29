"""suivi de la caméra (similitude par rapport à l'image 110) sur la zone du panier"""
import cv2, numpy as np, json
A = np.load("F_all.npy"); I0 = 40                      # images 40..129
def fr(i): return A[i - I0]
REF = 110
def gray(i): return cv2.cvtColor(fr(i), cv2.COLOR_BGR2GRAY)
def step(i, j, roi=(380, 150, 1080, 1250)):
    """transformation (2x3) qui envoie les points de l'image i vers l'image j"""
    x0, y0, x1, y1 = roi
    gi, gj = gray(i), gray(j)
    m = np.zeros_like(gi); m[y0:y1, x0:x1] = 255
    p = cv2.goodFeaturesToTrack(gi, 900, 0.01, 7, mask=m, blockSize=7)
    q, st, err = cv2.calcOpticalFlowPyrLK(gi, gj, p, None, winSize=(41, 41), maxLevel=4,
                                          criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 40, 0.01))
    p2, st2, _ = cv2.calcOpticalFlowPyrLK(gj, gi, q, None, winSize=(41, 41), maxLevel=4)
    ok = (st.ravel() == 1) & (st2.ravel() == 1) & (np.linalg.norm((p - p2).reshape(-1, 2), axis=1) < 0.7)
    M, inl = cv2.estimateAffinePartial2D(p[ok], q[ok], method=cv2.RANSAC, ransacReprojThreshold=1.2, maxIters=4000, confidence=0.999)
    return M, int(inl.sum()), int(ok.sum())
def comp(M2, M1):
    a = np.vstack([M1, [0, 0, 1]]); b = np.vstack([M2, [0, 0, 1]]); return (b @ a)[:2]
T = {REF: np.array([[1, 0, 0], [0, 1, 0]], float)}       # T[i] : repère de référence -> image i
log = {}
for i in range(REF, 126):
    M, n, k = step(i, i + 1); T[i + 1] = comp(M, T[i]); log[i + 1] = (n, k)
for i in range(REF, 84, -1):
    M, n, k = step(i, i - 1); T[i - 1] = comp(M, T[i]); log[i - 1] = (n, k)
for i in sorted(T):
    M = T[i]; s = float(np.hypot(M[0, 0], M[1, 0])); a = float(np.degrees(np.arctan2(M[1, 0], M[0, 0])))
    print(i, "dx=%7.1f dy=%7.1f éch=%.4f rot=%+.2f°" % (M[0, 2], M[1, 2], s, a), log.get(i))
json.dump({str(i): T[i].tolist() for i in T}, open("T.json", "w"))
