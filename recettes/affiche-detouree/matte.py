"""Détourage des deux personnes sur l'image figée de l'affiche : u2net_human_seg, passé une fois sur l'image entière
et une fois sur chaque moitié (plus de détail), puis on ne garde que les deux grandes silhouettes du premier plan."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import sys, numpy as np, cv2
sys.path.insert(0, f"{TRAVAIL}/kit")
from segment import person_mask as mask
im = cv2.imread(sys.argv[1]); H, W = im.shape[:2]
m0 = mask(im)
m = np.zeros((H, W), np.float32)
for x0, x1 in ((0, 620), (460, W)):                       # une passe par personne, sur une bande plus étroite
    sub = im[:, x0:x1]; ms = mask(sub)
    m[:, x0:x1] = np.maximum(m[:, x0:x1], ms)
m = np.maximum(m * (m0 > 0.25), m0 * 0.0)                  # la passe entière sert de garde-fou
b = (m > 0.5).astype(np.uint8)
n, lab, st, _ = cv2.connectedComponentsWithStats(b, 8)
keep = np.zeros_like(b)
for k in sorted(range(1, n), key=lambda k: -st[k, cv2.CC_STAT_AREA])[:2]:
    if st[k, cv2.CC_STAT_AREA] > 0.03 * H * W: keep |= (lab == k).astype(np.uint8)
keep = cv2.dilate(keep, np.ones((9, 9), np.uint8))
m = m * keep
m = cv2.GaussianBlur(m, (0, 0), 1.2)
cv2.imwrite(sys.argv[2], (np.clip(m, 0, 1) * 255).astype(np.uint8))
dbg = (im.astype(np.float32) * m[..., None] + np.float32([60, 200, 60]) * (1 - m[..., None])).astype(np.uint8)
cv2.imwrite(f"{TRAVAIL}/look/aff_matte.jpg", cv2.resize(dbg, (540, 960)), [cv2.IMWRITE_JPEG_QUALITY, 88])
print("couverture", round(float(m.mean()), 3))
