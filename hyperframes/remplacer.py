"""Remplace, sur un épisode déjà monté, l'ancien titre d'ouverture et l'ancienne signature de fin par les vagues de HyperFrames.

Pour un épisode déjà monté, sans refaire tout le montage : l'ancien habillage est gravé dans l'image, alors on refait les images
qu'il occupe. Sous chaque calque de rendre.py, un fond propre : l'image propre qui précède l'ancien habillage, figée (floutée
comme serie/fin.py pour la signature), ou des images préparées à part (fond.npy), refaites depuis le rush quand l'ancien titre
était sur un plan qui bouge : ne jamais figer un plan vivant à la place. Les autres images
du film ne sont pas touchées avant l'encodage. Le son d'origine est gardé tel quel, avec ses bruitages, auxquels on ajoute
ceux des nouveaux calques qui n'y sont pas encore (le toc du ballon, par exemple).

Usage : python3 remplacer.py plan.json

Le plan :
{
  "source": "Episode_Instagram.mp4", "sortie": "Episode_Instagram_vagues.mp4", "crf": 19,
  "ouverture": {
    "calque": "ouverture.mov",          rendu par rendre.py
    "depart": 150,                      image de la source où le calque démarre
    "images": [146, 237],               images de la source refaites, bornes comprises
    "fond": {"gel": 146, "zoom": [1.0, 1.07], "centre": [540, 1000]},
             ou {"fichier": "fond.npy"} : une image RGB 1080 x 1920 par image refaite
    "sons": [["toc-1.wav", 0.62, 0.9]]  bruitage, décalage depuis le départ du calque (s), volume ; un quatrième nombre
                                        coupe le fichier à cette durée (s), avec un fondu : ["toc-1.wav", 2.072, 0.5, 0.30]
                                        ne garde que le premier coup du toc, qui tombe à 2,2 s (le coup est à 0,128 s du début)
  },
  "fin": {
    "calque": "fin.mov", "depart": 3600,      première image de l'ancienne signature ; refaite jusqu'à la dernière
    "fond": {"gel": 3599, "flou": true},      dernière image propre, figée, floutée de 0,45 à 0,85 s comme fin.py
    "sons": [["toc-1.wav", 1.02, 1.0]]
  }
}
Si la fenêtre dépasse le calque, la dernière image du calque reste affichée (fin) ; sinon le fond seul continue (ouverture).
Sortie : H.264 (CRF du plan, 19 par défaut), son AAC 256 kb/s sans substitution de bruit ni stéréo d'intensité (les
réglages par défaut de ffmpeg mettent du souffle dans les aigus à chaque passage), fichier nettoyé (ni nom d'encodeur ni
métadonnées d'outil)."""
import json
import os
import subprocess
import sys

import cv2
import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 48000
ICI = os.path.dirname(os.path.abspath(__file__))
TAILLE = W * H * 3 // 2                      # une image yuv420p


def sonde(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v", "-show_entries",
                        "stream=nb_read_packets,width,height,r_frame_rate", "-of", "json", f], capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    assert (s["width"], s["height"], s["r_frame_rate"]) == (W, H, "30/1"), s
    return int(s["nb_read_packets"])


# --- BT.709, plage limitée : les images non touchées restent en yuv420p, octet pour octet ---
def vers_rgb(b):
    y = np.frombuffer(b, np.uint8, W * H).reshape(H, W).astype(np.float32)
    u = np.frombuffer(b, np.uint8, W * H // 4, W * H).reshape(H // 2, W // 2).astype(np.float32)
    v = np.frombuffer(b, np.uint8, W * H // 4, W * H * 5 // 4).reshape(H // 2, W // 2).astype(np.float32)
    Y = (y - 16) / 219
    U = np.repeat(np.repeat((u - 128) / 224, 2, 0), 2, 1)
    V = np.repeat(np.repeat((v - 128) / 224, 2, 0), 2, 1)
    R = Y + 1.5748 * V
    B = Y + 1.8556 * U
    G = (Y - 0.2126 * R - 0.0722 * B) / 0.7152
    return np.stack([R, G, B], -1) * 255.0               # pas d'écrêtage : l'aller-retour rend les octets d'origine


def vers_yuv(rgb):
    r, g, b = rgb[..., 0] / 255.0, rgb[..., 1] / 255.0, rgb[..., 2] / 255.0
    Y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    U = ((b - Y) / 1.8556).reshape(H // 2, 2, W // 2, 2).mean((1, 3))
    V = ((r - Y) / 1.5748).reshape(H // 2, 2, W // 2, 2).mean((1, 3))
    o = lambda x: np.clip(np.rint(x), 0, 255).astype(np.uint8).tobytes()
    return o(16 + 219 * Y) + o(128 + 224 * U) + o(128 + 224 * V)


def lisse(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


class Calque:
    """images RGBA d'un calque de rendre.py (ProRes 4444, alpha droit), lues à la demande"""
    def __init__(self, f):
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", f, "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgba",
                                   "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        self.derniere, self.fini = None, False

    def suivante(self):
        if not self.fini:
            b = self.p.stdout.read(W * H * 4)
            if len(b) == W * H * 4:
                self.derniere = np.frombuffer(b, np.uint8).reshape(H, W, 4)
            else:
                self.fini = True
        return self.derniere, self.fini


class Fenetre:
    def __init__(self, nom, c, n_source):
        self.nom, self.c = nom, c
        self.depart = int(c["depart"])
        self.k0, self.k1 = c.get("images", [self.depart, n_source - 1])
        self.fond = c["fond"]
        if "gel" in self.fond:
            assert self.fond["gel"] <= self.k0, "l'image figée doit précéder la fenêtre (ou en être la première image)"
        self.fichier = np.load(self.fond["fichier"], mmap_mode="r") if "fichier" in self.fond else None
        if self.fichier is not None:
            assert len(self.fichier) == self.k1 - self.k0 + 1, (len(self.fichier), self.k0, self.k1)
        self.calque, self.gel, self.flou = None, None, None
        self.tenir = nom == "fin"

    def garde(self, k, b):
        if "gel" in self.fond and k == self.fond["gel"]:
            self.gel = vers_rgb(b)
            if self.fond.get("flou"):
                fl = cv2.GaussianBlur(cv2.resize(self.gel, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 6.0)
                self.flou = cv2.resize(fl, (W, H), interpolation=cv2.INTER_CUBIC)

    def fond_de(self, k):
        if self.fichier is not None:
            return np.asarray(self.fichier[k - self.k0]).astype(np.float32)
        f = self.gel
        z0, z1 = self.fond.get("zoom", [1.0, 1.0])
        if z0 != 1.0 or z1 != 1.0:
            u = (k - self.k0) / max(1, self.k1 - self.k0)
            z = z0 + (z1 - z0) * u                         # resserrement régulier : l'image figée reste vivante jusqu'au bout
            cx, cy = self.fond.get("centre", [W / 2, H / 2])
            f = cv2.warpAffine(f, np.float32([[z, 0, cx - z * cx], [0, z, cy - z * cy]]), (W, H), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE)
        if self.flou is not None:
            beta = lisse(((k - self.depart) / FPS - 0.45) / 0.40)
            if beta > 0:
                f = f * (1 - beta) + self.flou * beta
        return f

    def image(self, k):
        f = self.fond_de(k)
        if k >= self.depart:
            if self.calque is None:
                self.calque = Calque(self.c["calque"])
            a, fini = self.calque.suivante()
            if a is not None and (not fini or self.tenir):
                al = a[..., 3:4].astype(np.float32) / 255.0
                f = f * (1 - al) + a[..., :3].astype(np.float32) * al
        return vers_yuv(f)


def son(fichier):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", fichier, "-map", "0:a:0", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def dossier_sons():
    for d in (os.environ.get("SFX"), os.path.expanduser("~/sfx"), os.path.join(ICI, "..", "sfx")):
        if d and os.path.exists(os.path.join(d, "toc-1.wav")):
            return d
    sys.exit("bruitages introuvables (~/sfx ou kit-montage/sfx)")


def main():
    plan = json.load(open(sys.argv[1], encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(sys.argv[1]))
    chemin = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    src, sortie = chemin(plan["source"]), chemin(plan["sortie"])
    n = sonde(src)
    fen = []
    for nom in ("ouverture", "fin"):
        if nom in plan:
            c = dict(plan[nom]); c["calque"] = chemin(c["calque"])
            if "fichier" in c["fond"]:
                c["fond"] = dict(c["fond"], fichier=chemin(c["fond"]["fichier"]))
            fen.append(Fenetre(nom, c, n))
            print("%s : images %d à %d refaites, calque à partir de %d" % (nom, fen[-1].k0, fen[-1].k1, fen[-1].depart))

    # --- image : on relit tout, on ne refait que les fenêtres ---
    tmpv, tmpa = sortie + ".v.mp4", sortie + ".a.m4a"
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-preset", "fast", "-crf", str(plan.get("crf", 19)), "-pix_fmt", "yuv420p",
                            "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", tmpv],
                           stdin=subprocess.PIPE)
    k = 0
    while True:
        b = dec.stdout.read(TAILLE)
        if len(b) < TAILLE:
            break
        for f in fen:
            f.garde(k, b)
        f = next((f for f in fen if f.k0 <= k <= f.k1), None)
        enc.stdin.write(f.image(k) if f else b)
        k += 1
    dec.wait(); enc.stdin.close(); enc.wait()
    assert k == n, (k, n)

    # --- son : celui d'origine, plus les bruitages des nouveaux calques ---
    a = son(src)
    sons = dossier_sons()
    for f in fen:
        for fichier, dec_s, vol, *coupe in f.c.get("sons", []):
            s = son(os.path.join(sons, fichier)) * float(vol)
            if coupe:                                              # ne garder que le début du fichier, fondu de 60 ms
                s = s[:int(round(float(coupe[0]) * SR))].copy()
                k = min(len(s), int(0.06 * SR))
                s[len(s) - k:] *= np.linspace(1.0, 0.0, k, dtype=np.float32)[:, None]
            i0 = int(round((f.depart / FPS + dec_s) * SR)); i1 = min(len(a), i0 + len(s))
            zone = a[i0:i1] + s[:i1 - i0]
            crete = float(np.abs(zone).max())
            if crete > 0.89:                                   # le bruitage ne doit pas faire saturer le mixage d'origine
                g = max(0.0, (0.89 - float(np.abs(a[i0:i1]).max())) / max(1e-6, float(np.abs(s[:i1 - i0]).max())))
                zone = a[i0:i1] + s[:i1 - i0] * min(1.0, g)
                print("  %s baissé (crête %.2f)" % (fichier, crete))
            a[i0:i1] = zone
            print("  %s à %.3f s (volume %.2f)" % (fichier, i0 / SR, vol))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0",
                    "-flags:a", "+bitexact", tmpa], input=a.astype(np.float32).tobytes(), check=True)

    # --- assemblage et nettoyage : ni nom d'encodeur ni métadonnées d'outil ---
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmpv, "-i", tmpa, "-map", "0:v", "-map", "1:a", "-c", "copy",
                    "-map_metadata", "-1", "-map_metadata:s", "-1", "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
                    "-fflags", "+bitexact", "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", sortie], check=True)
    os.remove(tmpv); os.remove(tmpa)
    print("%d images, dont %d refaites -> %s" % (n, sum(f.k1 - f.k0 + 1 for f in fen), sortie))


if __name__ == "__main__":
    main()
