"""Suivi de la personne dans un clip généré par IA : une boîte et un centre par image, pour le recadrage vertical (recadrer.py).
Le clip sort souvent à l'horizontale (ici 1280x720, 24 i/s). On le lit en BGR, on détoure la personne avec le modèle
du kit (segment.person_mask) et on garde la plus grande tache : [x, y, largeur, hauteur, surface, centre en x].
Entrée : clip/clip_ia.mp4. Sorties : clip/clip_ia.npy (images), clip/clip_ia_48k.wav (son), clip/boites.json.
Lancer depuis le dossier de travail, avec PYTHONPATH=kit et U2NET=<modèle u2net_human_seg.onnx> : python3 suivi.py"""
import numpy as np, cv2, json, subprocess, sys
import segment

SRC = sys.argv[1] if len(sys.argv) > 1 else "clip/clip_ia.mp4"
LARG, HAUT = 1280, 720


def lire():
    """les images du clip, en BGR, plage complète (le clip est en bt601 plage réduite)"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "scale=in_color_matrix=bt601:in_range=tv:out_range=pc,format=bgr24",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, HAUT, LARG, 3)


def boite(im):
    m = (segment.person_mask(im) > 0.5).astype(np.uint8)
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    if n < 2: return None
    k = 1 + int(np.argmax(st[1:, 4]))
    return [int(v) for v in st[k]] + [float(cen[k][0])]


if __name__ == "__main__":
    V = lire(); np.save("clip/clip_ia.npy", V)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-vn", "-ac", "2", "-ar", "48000", "clip/clip_ia_48k.wav"], check=True)
    B = [boite(np.ascontiguousarray(im)) for im in V]
    json.dump(B, open("clip/boites.json", "w"))
    print(len(B), "images,", sum(b is None for b in B), "sans personne")
