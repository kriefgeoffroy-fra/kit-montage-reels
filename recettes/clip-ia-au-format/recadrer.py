"""Un clip généré par IA (ici 1280x720, 24 i/s, 10 s, sorti à l'horizontale) mis au format vertical d'un épisode.
Cadre vertical qui suit la personne (et garde le panier pendant l'action), agrandi en 1080x1920. Les images d'origine sont jouées
à 30 i/s (vitesse 1,25) et une sur deux pendant la course vers le panier et le retour vers la caméra (vitesse 2,5) : aucune image n'est inventée.
Entrées, écrites par suivi.py : clip/clip_ia.npy (images), clip/boites.json (suivi par détourage), clip/clip_ia_48k.wav (son).
Sorties : clip/segment.npy (images du segment) et cclipia/audio48k.wav (son recalé, lu par assemble.py comme celui d'un rush).
Lancer depuis le dossier de travail : python3 recadrer.py"""
import numpy as np, cv2, json, subprocess, os, wave

W, H = 1080, 1920
V = np.load("clip/clip_ia.npy", mmap_mode="r"); NF = len(V)
B = json.load(open("clip/boites.json"))
# (première image, dernière exclue, pas) : pas 1 = vitesse 1,25 ; pas 2 = vitesse 2,5
SECTIONS = [(20, 40, 1),      # le ballon arrive, la personne l'attrape et se retourne
            (40, 106, 2),     # course vers le panier en dribblant
            (106, 164, 1),    # saut, ballon au panier, suspendue au cercle
            (164, 196, 2),    # retour au sol, puis vers la caméra
            (196, 234, 1)]    # bras levés, rire
IDX = [f for a, b, p in SECTIONS for f in range(a, b, p)]
N = len(IDX)

# centre du cadre (405 px de large sur 1280), image par image
cx = np.array([b[5] if b else np.nan for b in B], np.float32)
cx[np.isnan(cx)] = np.interp(np.flatnonzero(np.isnan(cx)), np.flatnonzero(~np.isnan(cx)), cx[~np.isnan(cx)]) if np.isnan(cx).any() else cx[np.isnan(cx)]
cx[:44] = np.minimum(cx[:44], 660)                   # au début, le ballon entre par la droite du cadre
for f in range(104, 170):                             # pendant l'action, le cadre garde le cercle (à gauche) et la personne
    k = min(1.0, (f - 104) / 8.0, (170 - f) / 8.0); cx[f] = cx[f] * (1 - k) + 590.0 * k
cx[196:] = np.minimum(cx[196:], 632)                  # à la fin, les bras levés tirent le centre : on reste sur le visage
g = cv2.getGaussianKernel(25, 6.0).ravel(); cx = np.convolve(np.pad(cx, 12, mode="edge"), g, mode="valid")
cx = np.clip(cx, 202.5, 1280 - 202.5)
SC = H / 720.0


def image(k):
    f = IDX[k]; x0 = cx[f] - 202.5
    im = cv2.warpAffine(np.asarray(V[f]), np.float32([[SC, 0, -x0 * SC], [0, SC, 0]]), (W, H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    im += 0.55 * (im - cv2.GaussianBlur(im, (0, 0), 2.0))                      # netteté après l'agrandissement
    if k < 4: a = 0.7 * (1 - k / 4.0); im = im * (1 - a) + 255 * a             # éclair blanc sur la coupe
    return np.clip(im, 0, 255).astype(np.uint8)


def son():
    """le son du clip, recalé section par section (même vitesse que l'image, hauteur conservée)"""
    os.makedirs("cclipia", exist_ok=True); morceaux = []
    for a, b, p in SECTIONS:
        v = 1.25 * p; t0, t1 = a / 24.0, b / 24.0
        filtre = "atempo=2.0,atempo=1.25" if p == 2 else "atempo=1.25"
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.4f}", "-t", f"{t1 - t0:.4f}", "-i", "clip/clip_ia_48k.wav", "-af", filtre,
                              "-f", "s16le", "-ac", "2", "-ar", "48000", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, np.int16).astype(np.float32).reshape(-1, 2) / 32768
        n = int(round(len(range(a, b, p)) / 30.0 * 48000)); x = np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n]
        k = 480; x[:k] *= np.linspace(0, 1, k)[:, None]; x[-k:] *= np.linspace(1, 0, k)[:, None]
        morceaux.append(x)
    # mise à niveau par section : les rebonds et l'action remontent, le rire redescend au niveau d'une voix du montage
    cibles = [-30.0, -30.0, -24.0, -28.0, -20.0]; out = []
    for x, c in zip(morceaux, cibles):
        niv = 20 * np.log10(np.sqrt((x.mean(1) ** 2).mean()) + 1e-9); g = float(np.clip(c - niv, -12, 12))
        out.append(x * 10 ** (g / 20)); print("  section : niveau %.1f dB, gain %+.1f dB" % (niv, g))
    x = np.clip(np.concatenate(out), -1, 1)
    with wave.open("cclipia/audio48k.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes((x * 32767).astype(np.int16).tobytes())
    return len(x) / 48000


if __name__ == "__main__":
    out = np.lib.format.open_memmap("clip/segment.npy", mode="w+", dtype=np.uint8, shape=(N, H, W, 3))
    for k in range(N): out[k] = image(k)
    out.flush(); print(N, "images, %.2f s" % (N / 30))
    print("son : %.2f s" % son())
    sel = [int(round(v)) for v in np.linspace(0, N - 1, 16)]
    cv2.imwrite("look/recadrer_planche.jpg", np.vstack([np.hstack([cv2.resize(np.asarray(out[i]), (216, 384), interpolation=cv2.INTER_AREA) for i in sel[r:r + 8]]) for r in (0, 8)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite("look/recadrer_net.jpg", np.hstack([np.asarray(out[i])[300:1260] for i in (70, 95, N - 12)]), [cv2.IMWRITE_JPEG_QUALITY, 90])
    print("images de la planche :", sel, "| entrées de section :", np.cumsum([0] + [len(range(a, b, p)) for a, b, p in SECTIONS]).tolist())
