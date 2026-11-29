"""Arrêt sur image de la fin : la personne vient de rater son tir et se retourne en riant, l'image se fige sous la pastille de la chute.
Entrée : gel2/fin_1080.npy (images du rush 120100 à partir de 486,585 s, même grille que le segment s8b). Sortie : gel2/gel2.npy (27 images).
Lancer depuis le dossier de travail : python3 gel2/gel2.py"""
import numpy as np, cv2

W, H, N = 1080, 1920, 27
K = 30                                   # image figée : 486,585 + 30/30 = 487,585 s, celle qui suit la dernière image de s8b
AX, AY = 800.0, 855.0                    # le visage : le cadre se resserre autour
SRC = np.load("gel2/fin_1080.npy", mmap_mode="r")[K]


def image(k):
    z = 1.0 + 0.06 * (1 - np.exp(-k / 2.2)) + 0.015 * k / (N - 1)
    tx = min(0.0, max(W - W * z, AX - z * AX)); ty = min(0.0, max(H - H * z, AY - z * AY))
    f = cv2.warpAffine(np.asarray(SRC), np.float32([[z, 0, tx], [0, z, ty]]), (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    a = 0.6 * max(0.0, 1 - k / 4.0)      # éclair blanc à l'arrêt
    if a > 0: f = f * (1 - a) + 255 * a
    return np.clip(f, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    out = np.stack([image(k) for k in range(N)]); np.save("gel2/gel2.npy", out)
    cv2.imwrite("look/gel2.jpg", np.hstack([cv2.resize(out[k], (270, 480), interpolation=cv2.INTER_AREA) for k in (0, 2, 5, 12, 26)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(out.shape)
