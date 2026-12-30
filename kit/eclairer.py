"""Éclairer une vidéo tournée le soir : une vidéo sombre en entrée, la même éclairée en sortie, et une image avant/après.
Usage : python3 eclairer.py video.mp4 [sortie.mp4]
  --essai        seulement l'image avant/après, trois moments de la vidéo, en une ou deux minutes : à regarder avant de
                 lancer le rendu complet
  --force 0.8    plus discret (1 par défaut ; 1,3 : plus fort)
  --de 12 --a 40 seulement ce passage, en secondes
  --quand-meme   éclairer même si la vidéo n'est pas sombre
Sorties : video_eclairee.mp4 (1080p, 30 i/s au plus, BT.709, son d'origine) et video_eclairee_avant_apres.jpg.

Partir du fichier du téléphone, jamais d'une copie passée par une messagerie : l'original en HDR (HLG ou PQ) garde bien plus
de lumière dans le noir. La sortie est au format du kit : ne pas repasser par sdr.py, analyze.py et la suite se font dessus.

Ce que fait l'outil, image par image :
1. le grain : chaque image est fusionnée avec ses voisines (deux à quatre de chaque côté) ramenées dessus par flot optique ;
   la différence entre deux moitiés de ces images dit ce qu'il reste de grain ;
2. les personnes : détourées par Robust Video Matting, leurs visages trouvés par YuNet ;
3. le voile : la nuit, une lampe dans le champ pose une couleur sur tout ce qui est sombre. Il se mesure sur ce qui devrait
   être noir chez la personne (cheveux, vêtements) et se retire couleur par couleur, sinon le visage vire au violet ;
4. la lumière : les visages montent tous du même nombre de crans, jusqu'à une luminosité tenue d'une image à l'autre ; elle
   retombe doucement sur les vêtements. Le décor garde la sienne, sauf s'il est lui aussi dans le noir ;
5. le grain que cette lumière révèle est lissé à proportion, et la couleur de la peau ramenée vers une teinte naturelle.

Une peau foncée reste foncée : tout le monde reçoit le même gain, mais une personne seule est amenée à la luminosité visée.
Regarder l'image avant/après : si le visage sort plus clair qu'en vrai, baisser --force.
Durée : une seconde et demie de calcul par image sur deux cœurs, soit trois quarts d'heure par minute de vidéo ; à lancer en
tâche de fond, ou seulement sur les passages gardés (--de, --a). Les modèles (15 Mo) se téléchargent une fois dans ~/models
(ou le dossier que donne la variable MODELES)."""
import argparse
import collections
import concurrent.futures
import fractions
import hashlib
import json
import os
import subprocess
import sys
import threading
import time

import cv2
import numpy as np
import onnxruntime as ort

import sdr

CIBLE = 0.15                 # luminosité visée pour les visages (lumière de l'écran, 0 à 1), avec --force 1
CIBLE_FOND = 0.05            # en dessous, le décor est débouché lui aussi
CIBLE_SEUL = 0.075           # luminosité visée pour le décor quand la vidéo ne montre aucun visage : c'est lui qu'on regarde
SOCLE = 0.002                # luminosité sous laquelle le grain ne dépend plus d'elle
CONTRASTE = 0.35             # rendu aux personnes très débouchées, que la lumière ajoutée aplatit
VOISINS = 21                 # images de part et d'autre qui lissent les réglages (0,7 s à 30 i/s)
LISSAGE = 7.0                # et leur poids (écart type, en images)
TENUE = 1 / 150              # ce qu'un morceau de personne perdu par le détourage perd à chaque image, avant de sortir
NITS = 130                   # blanc de référence d'une source HDR, comme sdr.py
LUM = np.array([.2126, .7152, .0722], np.float32)
PEAU = np.array([1.667, 1.0, .733], np.float32)          # couleur moyenne d'une peau sous une lumière neutre (rapport au vert)
MODELES = {
    # Robust Video Matting (GPL-3.0) : téléchargé à sa source, il ne fait pas partie du kit
    "rvm": ("rvm/rvm_mobilenetv3_fp32.onnx", "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828",
            "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"),
    # YuNet (MIT), d'OpenCV Zoo
    "yunet": ("yunet/face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
              "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"),
}


def modele(nom):
    """Chemin du modèle, téléchargé la première fois. Un fichier qui n'a pas la bonne empreinte est refusé."""
    rel, sha, url = MODELES[nom]
    p = os.path.join(os.path.expanduser(os.environ.get("MODELES", "~/models")), rel)
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        r = subprocess.run(["curl", "-fsSL", "-A", "Mozilla/5.0", "-o", p + ".part", url])
        if r.returncode:
            sys.exit(f"modèle {nom} : téléchargement refusé ({url}). Le poser à la main dans {p}.")
        os.replace(p + ".part", p)
    with open(p, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != sha:
            sys.exit(f"modèle {nom} : {p} n'est pas le fichier attendu (empreinte différente). L'effacer et relancer.")
    return p


# ------------------------------------------------------------------ petits outils
def pas(x, a, b):
    """0 avant a, 1 après b, une pente douce entre les deux"""
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def lum(im):
    return cv2.transform(im, LUM[None])


def plus_forte(im):
    """la voie la plus forte de chaque pixel"""
    r, v, b = cv2.split(im)
    return cv2.max(cv2.max(r, v), b)


def coder(x):
    """lumière de l'écran -> valeur d'image, 0 à 1 (courbe inverse du BT.1886, celle de sdr.py)"""
    return cv2.pow(np.clip(x, 0, 1), 1 / 2.4)


def mobius(x, seuil=.3, pic=10.0):
    """repli des hautes lumières du HDR, celui de sdr.py (tonemap=mobius de ffmpeg)"""
    m = np.maximum(plus_forte(x), 1e-6)
    a = -seuil * seuil * (pic - 1) / (seuil * seuil - 2 * seuil + pic)
    b = (seuil * seuil - 2 * seuil * pic + pic) / (pic - 1)
    s = np.where(m <= seuil, 1, (b * b + 2 * b * seuil + seuil * seuil) / (b - a) * (m + a) / (m + b) / m)
    return x * s[..., None].astype(np.float32)


def epaule(v):
    """repli doux au-dessus de 0,45 : la courbe reste au-dessus de la droite avant, et passe dessous après"""
    return cv2.min(v, 1 - .55 * cv2.exp((.45 - v) * 1.127))


def guide(im, r, eps):
    """filtre guidé d'une carte par elle-même : lisse les plages, garde les contours"""
    k = (2 * r + 1, 2 * r + 1)

    def b(a):
        return cv2.boxFilter(a, -1, k, borderType=cv2.BORDER_REFLECT)
    m = b(im)
    v = b(im * im) - m * m
    a = v / (v + eps)
    return b(a) * im + b(m - a * m)


def monter(a, comme):
    return cv2.pyrUp(a, dstsize=(comme.shape[1], comme.shape[0]))


# ------------------------------------------------------------------ la source
class Source:
    """Ce qu'on sait du fichier, et ses images en lumière linéaire (BT.709, 1 = blanc de l'écran)."""

    def __init__(self, chemin):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", chemin], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"{chemin} : illisible\n{r.stderr.strip()}")
        info = json.loads(r.stdout)
        flux = [s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
        if not flux:
            sys.exit(f"{chemin} : pas d'image dans ce fichier")
        self.chemin, self.v = chemin, flux[0]
        self.son = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
        self.duree = float(info["format"].get("duration") or self.v.get("duration") or 0)
        self.hdr = self.v.get("color_transfer") in sdr.HDR
        w, h = sdr.taille_affichee(self.v)
        e = min(1.0, 1080 / min(w, h))
        self.w, self.h = int(round(w * e / 8)) * 8, int(round(h * e / 8)) * 8
        r, m = (fractions.Fraction(self.v.get(c, "0/1").replace("/0", "/1")) for c in ("r_frame_rate", "avg_frame_rate"))
        if m and (r > 130 or abs(r - m) > m / 5):             # cadence variable : la moyenne, arrondie à une cadence courante
            r = min((fractions.Fraction(n) for n in (24, 25, 30, 50, 60, 120)), key=lambda n: abs(n - m))
        while r > 31:
            r /= 2
        self.cadence = r or fractions.Fraction(30)
        self.fps = float(self.cadence)

    def filtre(self):
        """lumière linéaire en BT.709. Une copie passée par une messagerie ne dit souvent plus ses couleurs : le cas courant"""
        inconnu = (None, "unknown", "unspecified", "reserved")
        if self.hdr:
            defaut = (("color_space", "min", "2020_ncl"), ("color_primaries", "p=2020:pin", "2020"))
        else:
            sd = min(self.v["width"], self.v["height"]) < 700
            defaut = (("color_space", "min", "170m" if sd else "709"), ("color_primaries", "p=709:pin", "709"), ("color_transfer", "tin", "709"))
        o = "".join(f":{z}={d}" for c, z, d in defaut if self.v.get(c) in inconnu)
        if self.v.get("color_range") in inconnu:
            o += ":rin=" + ("pc" if self.v.get("pix_fmt", "").startswith("yuvj") else "tv")
        return (f"zscale=w={self.w}:h={self.h}:filter=lanczos:t=linear:npl={NITS}{o},format=gbrpf32le,"
                "zscale=p=bt709,format=gbrpf32le")

    def _lire(self, avant, vf, n=None):
        cmd = ["ffmpeg", "-v", "error", "-nostdin", *avant, "-i", self.chemin, "-map", f"0:{self.v['index']}", "-vf", vf]
        if n:
            cmd += ["-frames:v", str(n)]
        p = subprocess.Popen(cmd + ["-pix_fmt", "gbrpf32le", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=1 << 24)
        taille = self.w * self.h * 12
        try:
            while True:
                b = p.stdout.read(taille)
                if len(b) < taille:
                    break
                v, bl, r = np.frombuffer(b, np.float32).reshape(3, self.h, self.w)
                yield cv2.merge([r, v, bl])
        finally:
            p.stdout.close()
            p.terminate()
            p.wait()

    def images(self, t0, n):
        """n images à la cadence de sortie, à partir de t0"""
        entrelace = "bwdif," if self.v.get("field_order") in ("tt", "bb", "tb", "bt") else ""
        return self._lire(["-ss", f"{max(0, t0):.5f}"], f"{entrelace}fps={self.cadence}:start_time=0,{self.filtre()}", n)

    def image_cle(self, t):
        """l'image clé la plus proche avant t : rapide, même en 4K"""
        for avant in (["-skip_frame", "nokey", "-noaccurate_seek"], []):
            for f in self._lire([*avant, "-ss", f"{t:.3f}"], self.filtre(), 1):
                return f
        return None

    def telle_quelle(self, f):
        """l'image d'avant, comme un écran ordinaire la montre (conversion de sdr.py)"""
        return (coder(mobius(f) if self.hdr else f) * 255 + .5).astype(np.uint8)


# ------------------------------------------------------------------ l'éclairage
class Eclairage:
    """Mesure et éclaire les images d'une vidéo. Les cartes de lumière se calculent au quart de la taille (red, puis gr)."""

    def __init__(self, src, force=1.0):
        self.src, self.force, self.w, self.h = src, force, src.w, src.h
        self.fond_vise = None                                # luminosité du décor derrière les visages, une fois débouché (main)
        self.sans_visage = False                             # vrai si la vidéo n'en montre aucun (main)
        self.wq, self.hq, self.w2, self.h2 = src.w // 4, src.h // 4, src.w // 2, src.h // 2
        self.ech = min(src.w, src.h) / 1080                  # les rayons des filtres suivent la taille de l'image
        self.x1, self.y1 = np.meshgrid(np.arange(self.w, dtype=np.float32), np.arange(self.h, dtype=np.float32))
        self.x2, self.y2 = self.x1[:self.h2, :self.w2], self.y1[:self.h2, :self.w2]
        self.xq, self.yq = self.x1[:self.hq, :self.wq] * 4 + 1.5, self.y1[:self.hq, :self.wq] * 4 + 1.5
        self.fil = threading.local()                         # un calcul de flot par fil d'exécution
        self.flot = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        o = ort.SessionOptions()
        o.intra_op_num_threads = min(8, os.cpu_count() or 2)
        self.rvm = ort.InferenceSession(modele("rvm"), o, providers=["CPUExecutionProvider"])
        self.grain = np.random.default_rng(0).random((self.h + 64, self.w + 64, 1), np.float32)
        if hasattr(cv2, "utils"):
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        self.yunet = cv2.FaceDetectorYN.create(modele("yunet"), "", (self.w2, self.h2), .6, .3, 50)
        self.oublier()

    def red(self, a):
        return cv2.resize(a, (self.wq, self.hq), interpolation=cv2.INTER_AREA)

    def gr(self, a):
        return cv2.resize(a, (self.w, self.h), interpolation=cv2.INTER_LINEAR)

    # -------------------------------------------------------------- 1. le grain
    def preparer(self, f):
        """l'image, son repère pour le flot optique (très débouché) et sa version floue pour comparer"""
        d = cv2.resize(f, (self.w2, self.h2), interpolation=cv2.INTER_AREA)
        g = cv2.GaussianBlur(cv2.log(np.maximum(lum(d), 0) + .003), (0, 0), 1.0) * 31.7 + 184
        return f, np.clip(g, 0, 255).astype(np.uint8), cv2.GaussianBlur(d, (0, 0), .9)

    def fusionner(self, images, k):
        """moyenne de l'image k et de ses voisines ramenées dessus ; un pixel mal recalé est écarté. Rend aussi la variance du
        grain qui reste (luminance et deux couleurs, au seizième) et son niveau dans les ombres."""
        if not hasattr(self.fil, "dis"):
            self.fil.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        f, g, b = images[k]
        somme, poids = [f.copy(), np.zeros_like(f)], [np.ones((self.h, self.w), np.float32), np.zeros((self.h, self.w), np.float32)]
        inv = 3.2 / (np.maximum(plus_forte(b), 0) + .0046)
        for j, (fj, gj, bj) in enumerate(images):
            if j == k:
                continue
            fl = self.fil.dis.calc(g, gj, None)
            x, y = self.x2 + fl[..., 0], self.y2 + fl[..., 1]
            r = cv2.remap(bj, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            dedans = (x >= 1) & (y >= 1) & (x <= self.w2 - 2) & (y <= self.h2 - 2)             # hors de la voisine, rien à prendre
            p = self.gr(np.clip(1.25 - plus_forte(cv2.absdiff(r, b)) * inv, 0, 1) * dedans)
            fl = self.gr(fl) * 2
            r = cv2.remap(fj, self.x1 + fl[..., 0], self.y1 + fl[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            m = (j - k) % 2                                  # une voisine sur deux dans chaque moitié
            cv2.accumulateProduct(r, cv2.merge([p, p, p]), somme[m])
            poids[m] += p
        out = (somme[0] + somme[1]) / (poids[0] + poids[1])[..., None]
        n = (somme[0] / poids[0][..., None] - somme[1] / np.maximum(poids[1], .05)[..., None]) * .5
        n[poids[1] < .5] = 0
        ny, L = cv2.transform(n, np.float32([[.299, .587, .114]])), np.maximum(lum(out), 0)
        var = [self.variance(z, L) for z in (ny, (n[..., 0] - ny) * .713, (n[..., 2] - ny) * .564)]
        Lq, nq = self.red(L), self.red(np.abs(ny))
        return out, var, float(np.mean(nq[Lq <= np.percentile(Lq, 25)])) * 1.25

    def variance(self, n, L):
        """variance locale du grain fin, relative à la luminosité (le grain grossit avec elle), lissée large et bornée : un bord
        mal recalé n'est pas du grain"""
        d = (n - monter(cv2.pyrDown(n), n)) / (L + SOCLE)
        s = cv2.GaussianBlur(cv2.resize(d * d, (self.w // 16, self.h // 16), interpolation=cv2.INTER_AREA), (0, 0), 3)
        return np.minimum(s, 4 * np.median(s))

    # -------------------------------------------------------------- 2. les personnes, 3. le voile, et les mesures
    def oublier(self):
        """un nouveau plan commence : le détourage repart sans mémoire"""
        self.memoire, self.neuf = [np.zeros([1, 1, 1, 1], np.float32)] * 4, True
        self.voile, self.gain_vue, self.avant = np.zeros((2, 4), np.float32), None, None

    def carte_voile(self, v, w, part=.92):
        """le voile, d'un bord à l'autre d'une image de largeur w (il change avec la lampe qui le donne)"""
        x = (np.arange(w, dtype=np.float32) + .5) * self.w / w
        u = np.clip((x - v[0, 3]) / max(80 * self.ech, v[1, 3] - v[0, 3]), -.3, 1.3)[:, None]
        return (part * np.maximum(v[0, :3] * (1 - u) + v[1, :3] * u, 0))[None].astype(np.float32)

    def reduire(self, f):
        """l'image à la taille du détourage : 720 pixels de petit côté"""
        return cv2.resize(f, (720, 720 * self.h // self.w) if self.w <= self.h else (720 * self.w // self.h, 720), interpolation=cv2.INTER_AREA)

    def deboucher(self, petit):
        """la vue donnée aux deux modèles : sans le voile, et assez claire pour qu'ils y voient"""
        p = np.maximum(petit - self.carte_voile(self.voile, petit.shape[1]), 0) * self.gain_vue
        return coder(p / (1 + lum(p)[..., None] * .8))

    def detourer(self, vue):
        e = {"src": np.ascontiguousarray(vue.transpose(2, 0, 1)[None]), "downsample_ratio": np.array([.375], np.float32)}
        e.update({f"r{i + 1}i": m for i, m in enumerate(self.memoire)})
        _, p, *self.memoire = self.rvm.run(None, e)
        return np.clip(self.gr(p[0, 0]), 0, 1)

    def amorcer(self, f, suivantes):
        """début d'un plan : la première image règle la vue, puis les suivantes passent à rebours, pour que le détourage ait déjà
        une mémoire quand il arrive à la première"""
        self.oublier()
        self.observer(f)
        self.memoire, self.avant = [np.zeros([1, 1, 1, 1], np.float32)] * 4, None
        for g in reversed(suivantes):
            self.detourer(self.deboucher(self.reduire(g)))

    def tenir(self, m, vue, visages):
        """le détourage lâche parfois un vêtement noir au bord de l'image, une seconde ou deux : ce qui était dans la personne, et n'a
        pas changé d'aspect depuis, y reste. Seulement sous le menton d'un visage filmé de près, là où il n'y a que le corps."""
        g = cv2.resize(cv2.cvtColor(vue, cv2.COLOR_RGB2GRAY), (self.wq, self.hq), interpolation=cv2.INTER_AREA)
        g = np.clip(cv2.GaussianBlur(g, (0, 0), 1.0) * 255, 0, 255).astype(np.uint8)
        t = self.red(m)
        if self.avant is not None:
            g0, t0 = self.avant
            fl = self.flot.calc(g, g0, None)
            x, y = self.x1[:self.hq, :self.wq] + fl[..., 0], self.y1[:self.hq, :self.wq] + fl[..., 1]
            g0, t0 = (cv2.remap(z, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) for z in (g0, t0))
            pareil = cv2.blur(cv2.absdiff(g, g0).astype(np.float32), (5, 5)) < 8
            t = np.where(pareil, np.maximum(t, t0 - TENUE), t)
        self.avant = g, t
        grand = max(visages, key=lambda v: v["boite"][3], default=None)
        if grand is None or grand["boite"][3] < .12 * self.h:
            return m
        x, y, w, h = grand["boite"]
        trou = cv2.erode(np.clip(t * 1.6, 0, 1), np.ones((5, 5), np.uint8)) * pas(self.yq, y + 1.05 * h, y + 1.35 * h)
        trou = cv2.GaussianBlur(trou, (0, 0), 2)
        return np.maximum(m, self.gr(trou)) if (trou > self.red(m) + .1).any() else m

    def observer(self, f):
        """(masque des personnes, mesures) d'une image ; la première d'un plan passe quatre fois, le temps de régler la vue"""
        fq, petit = self.red(cv2.GaussianBlur(f, (0, 0), 1.5)), self.reduire(f)
        if self.gain_vue is None:
            self.gain_vue = float(np.clip(.10 / max(float(np.median(lum(fq))), 1e-4), 1, 12))
        for tour in range(3 if self.neuf else 1):
            vue = self.deboucher(petit)
            m = self.detourer(vue)
            if self.neuf and tour == 0:
                m = self.detourer(vue)
            e = self.mesurer(fq, self.red(m), vue)
            if "voile" in e:
                self.voile = e["voile"] if not self.voile.any() or self.neuf else self.voile * .8 + e["voile"] * .2
            if e["visages"]:
                g = float(np.clip(.12 / max(min(v["net"] for v in e["visages"]), 1e-4), 1, 25))
                self.gain_vue = g if self.neuf else self.gain_vue * .7 + g * .3
        self.neuf = False
        return self.tenir(m, vue, e["visages"]), e

    def mesurer(self, fq, mq, vue):
        L, e = lum(fq), {"personnes": float(mq.mean()), "visages": []}
        z = cv2.erode(mq, np.ones((9, 9), np.uint8)) > .97
        if z.sum() > 200:                                    # le voile : ce que montrent les 4 % les plus sombres de la personne
            x = self.xq[z]
            milieu, o = np.median(x), []
            for c in (z & (self.xq < milieu), z & (self.xq >= milieu)):
                o.append([*np.percentile(fq[c], 4, axis=0), self.xq[c].mean()] if c.sum() > 50 else [0, 0, 0, self.w / 2])
            e["voile"] = np.array(o, np.float32)
        z = mq < .05
        e["fond"] = float(np.median(L[z])) if z.sum() > 500 else None
        p = np.maximum(fq - self.carte_voile(e.get("voile", self.voile), self.wq), 0)
        Lp = lum(p)
        petit = (cv2.resize(vue, (self.w2, self.h2), interpolation=cv2.INTER_AREA)[..., ::-1] * 255).astype(np.uint8)
        _, trouves = self.yunet.detect(np.ascontiguousarray(petit))
        for q in trouves if trouves is not None else []:
            x, y, w, h = q[:4] * 2
            if h < .03 * self.h:                             # trop petit pour qu'on règle la lumière dessus
                continue
            el = np.zeros((self.hq, self.wq), np.uint8)
            cv2.ellipse(el, (int((x + w / 2) / 4), int((y + h * .52) / 4)), (max(2, int(w * .09)), max(2, int(h * .09))), 0, 0, 360, 255, -1)
            el = el > 0
            if not el.any() or mq[el].mean() < .6:           # un portrait sur une affiche, quelqu'un du fond
                continue
            a, b = np.percentile(Lp[el], [30, 75])
            t = p[el][(Lp[el] >= a) & (Lp[el] <= b)].mean(0)
            e["visages"].append({"boite": (x, y, w, h), "brut": float(np.median(L[el])), "net": max(float(np.median(Lp[el])), 1e-5),
                                 "teint": t / max(float(t[1]), 1e-6)})
        if e["visages"]:
            p = np.array([v["boite"][2] * v["boite"][3] for v in e["visages"]])
            p = p / p.sum()
            e["brut"], e["net"] = (float(np.exp((p * np.log([v[c] for v in e["visages"]])).sum())) for c in ("brut", "net"))
            e["teint"] = (p[:, None] * np.array([v["teint"] for v in e["visages"]])).sum(0)
            e["lampe"] = self.lampe([v["boite"] for v in e["visages"]])
        return e

    def lampe(self, boites, creux=.62):
        """lumière douce : pleine sur les visages et le cou, elle retombe sur les vêtements"""
        c = np.full((self.hq, self.wq), creux, np.float32)
        for x, y, w, h in boites:
            d = np.sqrt(((self.xq - x - w / 2) / (w * .78)) ** 2 + ((self.yq - y - h * .56) / (h * .86)) ** 2)
            c = np.maximum(c, 1 - (1 - creux) * pas(d, .85, 2.0))
        return c

    # -------------------------------------------------------------- les réglages d'une image, d'après ses voisines
    def regler(self, voisines, fond_courant):
        """voisines : [(poids, mesures)] du même plan. fond_courant : luminosité habituelle du décor dans la vidéo."""
        def moyenne(cle, log=False):
            v = [(p, e[cle]) for p, e in voisines if e.get(cle) is not None]
            t = sum(p for p, _ in v)
            if not v or t <= 0:
                return None
            s = sum(p * (np.log(np.maximum(x, 1e-6)) if log else np.asarray(x)) for p, x in v) / t
            return np.exp(s) if log else s
        r = {"bruit": float(moyenne("bruit")), "gain": 1.0, "fond": 1.0, "crans": 0.0, "voilee": 0.0}
        fond = moyenne("fond", True)
        if fond is not None:
            fond = float(fond)
            r["niveau"] = fond
            r["crans"] = float(np.clip(.75 * np.log2(CIBLE_FOND * self.force / fond), 0, 3))      # décor dans le noir
            haut = max(fond_courant, .25)                    # le téléphone a trop ouvert : le décor brûle, on le retient
            r["fond"] = float(np.clip((haut / fond) ** .5, .7, 1)) * float(np.clip((CIBLE * 1.3 / fond) ** .25, .8, 1))
        net = moyenne("net", True)
        if net is None:
            plus = 0.0
            if fond and self.fond_vise:                      # un plan sans visage suit les autres, pour ne pas retomber dans le noir
                plus = float(np.log2(self.fond_vise / fond))
            elif fond and self.sans_visage:
                plus = .85 * float(np.log2(CIBLE_SEUL * self.force / fond))
            r["crans"] = min(3.0, max(r["crans"], plus))
            return r
        net = float(net)
        presence = sum(p for p, e in voisines if e.get("net") is not None) / sum(p for p, _ in voisines)
        voile, brut, teint = moyenne("voile"), float(moyenne("brut", True)), moyenne("teint")
        if voile is None:                                    # une personne trop petite pour le mesurer
            voile = np.zeros((2, 4), np.float32)
        cible = CIBLE * self.force
        cible *= 1 - .2 * float(np.clip((cible / net - 2) / 8, 0, 1))              # plus c'était noir, plus on reste dans la nuit
        g = float(np.clip(cible / net, 1, 32)) ** float(pas(presence, 0, .5))
        if fond:                                             # un visage bien plus clair que tout ce qui l'entoure a l'air collé dessus
            r["crans"] = float(np.clip(max(r["crans"], np.log2(net * g / fond / max(1.8, brut / fond))), 0, 3))
        part = float(np.interp(teint[2], [1.1, 1.9], [.45, .6]))         # la peau revient vers sa teinte, à moitié seulement
        q = np.clip((PEAU / np.maximum(teint, 1e-3)) ** part, .6, 1.25)
        q = q * (LUM * teint).sum() / (q * LUM * teint).sum()
        voilee, ouvert = float(pas(voile[:, :3].mean(0) @ LUM / brut, .02, .12)), float(np.clip((g - 2) / 8, 0, 1))
        # retirer un voile aplatit tout : le contraste revient d'autant ; sans voile, il est resté dans l'image
        r.update(gain=g, cible=cible, ouvert=ouvert, voilee=voilee, dur=ouvert * (.25 + .75 * voilee), teint=q.astype(np.float32),
                 lampe=moyenne("lampe").astype(np.float32), voile=voile.astype(np.float32), part=.92 * voilee)
        return r

    # -------------------------------------------------------------- 4. la lumière
    def eclairer(self, f, m, r, var, numero=0):
        """f : image fusionnée ; m : masque des personnes ; r : réglages ; var : grain restant. Rend l'image finie, 8 bits."""
        L = brut = np.maximum(self.red(lum(f)), 0)
        seuil = 11 * r["bruit"]                              # sous ce niveau, il n'y a que du grain : il reste dans le noir
        fq = cv2.GaussianBlur(self.red(f), (0, 0), 1.0)      # une couleur franche compte autant que la luminosité : un rouge sombre n'est pas du grain
        coul = ((plus_forte(fq) + plus_forte(-fq)) * .5 * (1 - r["voilee"])) ** 2
        k = np.ones((self.hq, self.wq), np.float32)
        if r["crans"] > .05:                                 # le décor : les ombres montent, les lampes ne bougent pas
            base = guide(cv2.log(L + 5e-5) * 1.4427, max(4, int(20 * self.ech)), .2)
            k = np.exp2(r["crans"] * (1 - pas(base - np.log2(r["niveau"]), 0, 5)))
            b2 = np.exp2(2 * base) + coul
            k = 1 + (k - 1) * b2 / (b2 + seuil * seuil)
        k = (k * r["fond"]).astype(np.float32)
        x = f * self.gr(k)[..., None]
        x = mobius(self.gamut(x)) if self.src.hdr else np.minimum(self.gamut(x), 1)
        ev, a, pente = np.log2(np.maximum(k, 1)), None, 1.0
        if r["gain"] > 1.02:
            a = np.clip((cv2.GaussianBlur(m, (0, 0), 1.5 * self.ech) - .04) / .92, 0, 1)
            aq = self.red(a)
            pers, Lp, evp, z = self.personnes(f, a, aq, k, coul, seuil, r)
            x[z] += (pers - x[z]) * a[z][..., None]
            ev, L, pente = ev * (1 - aq) + evp * aq, L * (1 - aq) + Lp * aq, 1 + CONTRASTE * r["dur"] * aq
        c = coder(x)
        c = self.nettoyer(c, var, brut, L, ev, pente, 0 if a is None else r["ouvert"] * aq, .2 + .5 * r["voilee"])
        dy, dx = (numero * 37) % 64, (numero * 23) % 64      # tramage : pas de marches dans les dégradés sombres
        return np.clip(c * 255 + self.grain[dy:dy + self.h, dx:dx + self.w], 0, 255).astype(np.uint8)

    @staticmethod
    def gamut(x):
        """une couleur hors du BT.709 (voie négative) se désature au lieu de se couper"""
        bas = -plus_forte(-x)
        z = bas < 0
        if z.any():
            v, b = x[z], bas[z][:, None]
            L = np.maximum(v @ LUM, 1e-6)[:, None]
            x[z] = np.maximum(L + (v - L) * (L / (L - b)), 0)
        return x

    def personnes(self, f, a, aq, k_decor, coul, seuil, r):
        """les personnes éclairées, dans leur cadre z ; a : leur masque, aq : le même au quart"""
        ouvert, dur, cible = r["ouvert"], r["dur"], r["cible"]
        Lp = np.maximum(self.red(lum(np.maximum(f - self.carte_voile(r["voile"], self.w, r["part"]), 0))), 0)
        ref = float(np.log2(cible / r["gain"] + 5e-5))
        base = guide((cv2.log(Lp + 5e-5) * 1.4427) * aq + ref * (1 - aq), max(4, int(14 * self.ech)), .12)
        d = base - ref                                       # en crans, au-dessus ou au-dessous du visage
        k = r["gain"] * np.exp2(np.where(d > 0, -.38 * d, .25 * dur * d)) * r["lampe"]      # le côté éclairé monte moins
        b2 = np.exp2(2 * base) + coul
        porte = 1 - ouvert + ouvert * b2 / (b2 + seuil * seuil)
        k = np.maximum(k, k_decor) * porte                   # jamais moins que le décor : les vêtements noirs gardent leurs détails
        teint = 1 + (r["teint"] - 1) * np.clip(1 - d / 1.6, 0, 1)[..., None]                   # peau corrigée dans l'ombre seulement
        ys, xs = np.where(aq > 0)
        y0, y1, x0, x1 = (max(0, ys.min() - 4), min(self.hq, ys.max() + 5), max(0, xs.min() - 4), min(self.wq, xs.max() + 5)) if len(ys) else (0, 2, 0, 2)
        zq, z = (slice(y0, y1), slice(x0, x1)), (slice(4 * y0, 4 * y1), slice(4 * x0, 4 * x1))
        taille = (4 * (x1 - x0), 4 * (y1 - y0))

        def gr(c):
            return cv2.resize(c, taille, interpolation=cv2.INTER_LINEAR)
        x = np.maximum(f[z] - self.carte_voile(r["voile"], self.w, r["part"])[:, z[1]], 0)
        sure = cv2.GaussianBlur(cv2.resize(x, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA), (0, 0), 1.0)
        sure = (plus_forte(sure) + plus_forte(-sure)) ** 2   # une couleur qui dépasse le grain et le voile est une vraie couleur
        sure = gr(sure / (sure + (seuil + .3 * r["part"] * float(r["voile"][:, :3].mean(0) @ LUM)) ** 2))
        x *= gr((k[..., None] * teint).astype(np.float32)[zq])
        if dur > .01:                                        # un peu de contraste et de couleur, perdus en débouchant
            x = cible * cv2.pow(x / cible, 1 + CONTRASTE * dur)
        lx = lum(x)
        noir = 1 - .65 * ouvert * (1 - np.clip((lx - .002) / .02, 0, 1)) * (1 - sure)          # pas de fausse couleur dans le noir
        x = lx[..., None] + (x - lx[..., None]) * noir[..., None]
        # les bords : la couleur de l'intérieur, étalée, plutôt que celle du décor qui déteint sur eux
        a = a[z]
        w, flou, q = a ** 6, 2.25 * self.ech, (x1 - x0, y1 - y0)
        bord = cv2.GaussianBlur(cv2.resize(x * w[..., None], q, interpolation=cv2.INTER_AREA), (0, 0), flou)
        bord /= np.maximum(cv2.GaussianBlur(cv2.resize(w, q, interpolation=cv2.INTER_AREA), (0, 0), flou), 1e-2)[..., None]
        bord = cv2.min(gr(bord), x / np.maximum(a, .35)[..., None] + .003)
        x = bord + (x - bord) * np.clip((a - .86) / .12, 0, 1)[..., None]
        fort = np.maximum(plus_forte(x), 1e-6)               # les reflets virent au blanc plutôt qu'à l'orange
        x = x * (.4 * epaule(fort) / fort)[..., None] + .6 * epaule(x)
        return x, Lp, np.log2(np.maximum(k, 1)), z

    # -------------------------------------------------------------- 5. le grain révélé
    def nettoyer(self, c, var, brut, L, ev, pente, ouvert, couleur):
        """filtre de Wiener local, échelle par échelle, réglé sur le grain mesuré : ce qui dépasse le grain est gardé.
        brut, L : luminosité avant et après le retrait du voile"""
        petit = (self.w // 16, self.h // 16)
        y = cv2.cvtColor(c, cv2.COLOR_RGB2YCrCb)
        cq = self.red(y[..., 0])
        K = cq * pente / (L + 2e-4)                          # combien l'éclairage a grossi le grain, à chaque endroit
        # dans les ombres, l'encodeur du téléphone laisse des taches que deux images voisines partagent : la mesure ne les voit pas
        taches = ouvert * .0045 * np.clip(K * cv2.pow(brut, .583) - 1, 0, 7) * np.clip((.45 - cq) / .25, 0, 1)
        K = K * (L + SOCLE) / 2.4 * np.clip(ev / 1.5, 0, 1)
        K, ombre = (cv2.resize((z * z).astype(np.float32), petit, interpolation=cv2.INTER_AREA) for z in (K, taches))
        sy = np.maximum(var[0] * K, ombre)
        if sy.max() < 1e-6:                                  # un quart de niveau sur 255 : rien à lisser
            return c
        o = [self.wiener(y[..., 0], sy, (1.4, 1.35, 1.2, 1.0), .8, (.7, .5, .45, .7))]
        q = self.red(y[..., 1:])
        for i in (0, 1):
            s = np.maximum(var[1 + i] * K, ombre * couleur)
            lisse = self.wiener(q[..., i], s, (2.4, 2.6, 2.6, 1.5), 2.0, (0, 0, 0, .3))
            fin = np.clip(1.4 - np.sqrt(cv2.resize(s, (self.wq, self.hq), interpolation=cv2.INTER_LINEAR)) / .006, 0, 1)
            o.append(self.gr(lisse) + (y[..., 1 + i] - self.gr(q[..., i])) * self.gr(fin))
        return cv2.cvtColor(cv2.merge([z.astype(np.float32) for z in o]), cv2.COLOR_YCrCb2RGB)

    @staticmethod
    def wiener(y, s, facteurs, force, reste):
        """s : variance du grain fin. Le grain des téléphones pèse autant à chaque échelle (facteurs)."""
        etages = []
        for _ in facteurs:
            b = cv2.pyrDown(y)
            etages.append(y - monter(b, y))
            y = b
        for d, fac, r in reversed(list(zip(etages, facteurs, reste))):
            sd = cv2.resize(s, (d.shape[1], d.shape[0]), interpolation=cv2.INTER_LINEAR) * (fac * fac * force)
            y = monter(y, d) + d * np.clip(1 - sd / np.maximum(cv2.GaussianBlur(d * d, (0, 0), 1.3), 1e-9), r, 1)
        return y


# ------------------------------------------------------------------ toute la vidéo
def parcourir(src, E, t0, n, rayon, fond_courant, garder=()):
    """Rend (numéro, image éclairée, image d'avant ou None), dans l'ordre. Fusions et éclairages sont calculés en parallèle, le
    détourage suit l'ordre des images. garder : les numéros dont on veut aussi l'image d'avant."""
    fils = max(2, (os.cpu_count() or 2) // 2)
    pool = concurrent.futures.ThreadPoolExecutor(fils)

    def fusions():
        brut, plan, vign, ecarts, avant = {}, {}, None, collections.deque(maxlen=20), {}
        attente, lu, k, fini = collections.deque(), 0, 0, False
        images = src.images(t0, n)
        while True:
            while not fini and lu <= k + rayon:
                f = next(images, None)
                if f is None:
                    fini = True
                    break
                brut[lu] = E.preparer(f)
                v = cv2.resize(brut[lu][1], (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
                e = float(np.abs(v - vign).mean()) if vign is not None else 0
                coupe = vign is not None and e > 14 and e > 4 * (np.median(ecarts) if ecarts else 0)
                plan[lu] = plan.get(lu - 1, 0) + int(coupe)
                ecarts.append(e)
                vign = v
                if lu in garder:
                    avant[lu] = src.telle_quelle(f)
                lu += 1
            if k < lu:
                j = [i for i in range(max(0, k - rayon), min(lu, k + rayon + 1)) if plan[i] == plan[k] and i in brut]
                attente.append((k, plan[k], pool.submit(E.fusionner, [brut[i] for i in j], j.index(k)), avant.pop(k, None)))
                k += 1
                for i in [i for i in brut if i < k - rayon]:
                    del brut[i]
            while attente and (len(attente) > fils or k >= lu):
                i, p, fut, av = attente.popleft()
                yield (i, p, *fut.result(), av)
            if fini and k >= lu and not attente:
                return

    def observees():
        flux, venir, plan, tenu, suite = fusions(), collections.deque(), None, None, 0
        while True:
            while len(venir) < 8 and (x := next(flux, None)) is not None:
                venir.append(x)
            if not venir:
                return
            i, p, f, var, bruit, av = venir.popleft()
            if p != plan:
                E.amorcer(f, [x[2] for x in venir if x[1] == p])
                plan, tenu, suite = p, None, 0
            m, e = E.observer(f)
            e["bruit"] = bruit
            suite = min(10, suite + 1) if e["visages"] else max(0, suite - 1)
            if e["visages"] and suite >= 5:                  # un visage vu une seule fois peut être une erreur
                tenu = {c: e[c] for c in ("brut", "net", "teint", "lampe", "personnes")}
            elif tenu and not e["visages"] and e["personnes"] > .35 * tenu["personnes"]:       # il tourne la tête : la lumière reste
                e.update({c: tenu[c] for c in ("brut", "net", "teint", "lampe")})
            yield i, p, f.astype(np.float16), (m * 255 + .5).astype(np.uint8), e, var, av

    poids = np.exp(-(np.arange(-VOISINS, VOISINS + 1) / LISSAGE) ** 2 / 2)
    file, mesures, rendus, source, fini = collections.deque(), {}, collections.deque(), observees(), False
    while not fini or file or rendus:
        while not fini and (not file or max(mesures) < file[0][0] + VOISINS):
            x = next(source, None)
            if x is None:
                fini = True
            else:
                file.append(x)
                mesures[x[0]] = (x[1], x[4])
        if file:
            i, p, f, m, e, var, av = file.popleft()
            v = [(poids[j - i + VOISINS], mesures[j][1]) for j in range(i - VOISINS, i + VOISINS + 1) if j in mesures and mesures[j][0] == p]
            r = E.regler(v, fond_courant)
            rendus.append((i, av, r, pool.submit(lambda f, m, r, var, i: E.eclairer(f.astype(np.float32), m.astype(np.float32) / 255, r, var, i), f, m, r, var, i)))
            mesures.pop(i - VOISINS, None)
        while rendus and (len(rendus) > fils or not file):
            i, av, r, fut = rendus.popleft()
            yield i, fut.result(), av, r
    pool.shutdown()


def analyser(src, E, t0, t1):
    """Coup d'œil sur toute la vidéo, d'après ses images clés : [(instant, mesures)]"""
    o, n = [], int(np.clip(2 * (t1 - t0), 4, 16))
    for i in range(n):
        t = t0 + (i + .5) / n * (t1 - t0)
        f = src.image_cle(t)
        if f is not None:
            E.oublier()
            o.append((t, E.observer(f)[1]))
    if not o:
        sys.exit("aucune image lisible dans cette vidéo (il faut un ffmpeg compilé avec zimg, pour son filtre zscale)")
    E.oublier()
    return o


def moment(src, E, t, rayon, fond_courant):
    """(avant, après) d'un seul instant : ce que donnera le rendu complet, sans le calculer"""
    ims = list(src.images(t - rayon / src.fps, 2 * rayon + 1))
    k = min(rayon, len(ims) - 1)
    f, var, bruit = E.fusionner([E.preparer(f) for f in ims], k)
    E.amorcer(f, ims[k + 1:])
    m, e = E.observer(f)
    e["bruit"] = bruit
    return src.telle_quelle(ims[k]), E.eclairer(f, m, E.regler([(1.0, e)], fond_courant), var)


def planche(paires, sortie):
    """L'image avant/après : une paire par moment."""
    from PIL import Image, ImageDraw, ImageFont
    h, w = paires[0][1].shape[:2]
    debout = h > w
    L = 540 if debout else 960
    H, bande = int(round(L * h / w)), 64
    poppins = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "serie", "polices", "Poppins-SemiBold.ttf")
    police = ImageFont.truetype(poppins, 34) if os.path.exists(poppins) else ImageFont.load_default(34)
    cols, lignes = (len(paires), 2) if debout else (2, len(paires))
    im = Image.new("RGB", (cols * L + (cols - 1) * 8, lignes * (H + bande)), (16, 17, 20))
    d = ImageDraw.Draw(im)
    for i, (t, *deux) in enumerate(paires):
        for j, (nom, a) in enumerate(zip(("Avant", "Après"), deux)):
            c, li = (i, j) if debout else (j, i)
            x, y = c * (L + 8), li * (H + bande)
            im.paste(Image.fromarray(cv2.resize(a, (L, H), interpolation=cv2.INTER_AREA)), (x, y + bande))
            d.text((x + 18, y + bande // 2), f"{nom}, {int(t // 60)}:{t % 60:04.1f}".replace(".", ","), font=police, fill=(255, 255, 255), anchor="lm")
    im.save(sortie, quality=92)


def encodeur(src, sortie, t0, t1):
    son = []
    if src.son:
        son = ["-map", f"1:{src.son['index']}", "-c:a"]
        if t0 == 0 and t1 == src.duree and src.son["codec_name"] in ("aac", "mp3", "ac3", "eac3", "alac", "opus"):
            son += ["copy"]
        else:                                                # une copie ne se coupe pas au milieu d'une trame : un passage se réencode, une seule fois
            son += ["aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-flags:a", "+bitexact", "-af", f"atrim=0:{t1 - t0:.5f}"]
    return subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{src.w}x{src.h}", "-r", str(src.cadence), "-i", "pipe:0",
                             "-ss", f"{t0:.5f}", "-i", src.chemin, "-map", "0:v", *son,
                             "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=yuv420p",
                             "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709",
                             "-colorspace", "bt709", "-color_range", "tv", "-map_metadata", "-1", sortie], stdin=subprocess.PIPE)


def nombre(x):
    return f"{x:.1f}".replace(".", ",")


def decimal(x):
    """0.8 ou 0,8"""
    return float(x.replace(",", "."))


def temps(s):
    return f"{round(s / 60)} min" if s > 90 else f"{round(s)} s"


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0], usage=__doc__.split("\n")[1].replace("Usage : ", ""))
    a.add_argument("video")
    a.add_argument("sortie", nargs="?")
    a.add_argument("--essai", action="store_true", help="seulement l'image avant/après")
    a.add_argument("--force", type=decimal, default=1.0, help="0,8 : plus discret ; 1,3 : plus fort")
    a.add_argument("--de", type=decimal, default=0.0, help="début du passage, en secondes")
    a.add_argument("--a", type=decimal, help="fin du passage, en secondes")
    a.add_argument("--quand-meme", action="store_true", help="éclairer même une vidéo qui n'est pas sombre")
    a = a.parse_args()
    if not .3 <= a.force <= 2.5:
        sys.exit("--force : entre 0,3 et 2,5")
    src = Source(a.video)
    t0, t1 = max(0.0, a.de), min(a.a or src.duree, src.duree)
    if t1 - t0 < .1:
        sys.exit(f"rien à éclairer entre {t0:g} et {t1:g} s : la vidéo dure {nombre(src.duree)} s")
    sortie = a.sortie or os.path.splitext(a.video)[0] + "_eclairee.mp4"
    if os.path.exists(sortie) and os.path.samefile(sortie, a.video):
        sys.exit("la sortie ne peut pas être la vidéo d'origine")
    image = os.path.splitext(sortie)[0] + "_avant_apres.jpg"
    os.makedirs(os.path.dirname(os.path.abspath(sortie)), exist_ok=True)
    print(f"{a.video} : {src.w}x{src.h}, {nombre(src.fps)} i/s, {'HDR' if src.hdr else 'SDR'}, {nombre(t1 - t0)} s", flush=True)

    # --- coup d'œil : la vidéo est-elle sombre, et de combien ?
    E, debut = Eclairage(src, a.force), time.time()
    vues = analyser(src, E, t0, t1)
    niveau = lambda x: min(255, round(float(x) ** (1 / 2.4) * 255))
    visages = [e["brut"] for _, e in vues if e["visages"]]
    fonds = [e["fond"] for _, e in vues if e["fond"]]
    fond_courant = float(np.median(fonds)) if fonds else CIBLE_FOND
    vise = CIBLE * a.force
    if visages:
        print(f"visages : {niveau(np.median(visages))} sur 255 en moyenne, {niveau(min(visages))} au plus sombre (visé : {niveau(vise)}) ; décor : {niveau(fond_courant)}")
    else:
        print(f"pas de visage assez grand : toute l'image sera débouchée ensemble. Décor : {niveau(fond_courant)} sur 255")
    sombre = np.median(visages) < .7 * vise if visages else fond_courant < .6 * CIBLE_SEUL * a.force
    if not sombre and not a.quand_meme:
        print("Cette vidéo n'est pas sombre : rien à éclairer (--quand-meme pour le faire quand même).")
        sys.exit(3)
    E.sans_visage = not visages
    montes = [(e["fond"], E.regler([(1.0, {**e, "bruit": 0.0})], fond_courant)["crans"]) for _, e in vues if e["visages"] and e["fond"]]
    if montes and np.median([c for _, c in montes]) > .3:
        E.fond_vise = float(np.median([f * 2 ** c for f, c in montes]))
    gains = [vise / e["net"] for _, e in vues if e["visages"]] or [(CIBLE_SEUL * a.force / fond_courant) ** .85]
    gain = float(np.percentile(gains, 75))
    rayon = 4 if gain > 6 else 3 if gain > 3 else 2          # plus on pousse, plus il faut d'images contre le grain
    if visages:                                              # regler() retient un peu les plus fortes
        gain *= 1 - .2 * float(np.clip((gain - 2) / 8, 0, 1))
    print(f"lumière multipliée par {nombre(max(1, gain))} environ, {2 * rayon + 1} images fusionnées" +
          (" ; au-delà de 15, le grain se verra encore dans les ombres" if gain > 15 else ""), flush=True)

    # --- trois moments : le plus sombre de chaque tiers, avec un visage si possible
    tiers = [[(e.get("brut", 9), t) for t, e in vues if t0 + (t1 - t0) * i / 3 <= t < t0 + (t1 - t0) * (i + 1) / 3] for i in range(3)]
    instants = [min(z)[1] if min(z)[0] < 9 else z[len(z) // 2][1] for z in tiers if z]
    if a.essai:
        paires = [(t, *moment(src, E, t, rayon, fond_courant)) for t in instants]
        planche(paires, image)
        print(f"{image} ({round(time.time() - debut)} s). Trop clair ou trop sombre : --force.")
        return

    n = max(1, int(round((t1 - t0) * src.fps)))
    numeros = {min(n - 1, int(round((t - t0) * src.fps))): t for t in instants}
    tmp = sortie + ".part.mp4"
    enc, debut, dernier, paires, faites, premiere = encodeur(src, tmp, t0, t1), time.time(), time.time(), [], 0, None
    try:
        for i, im, av, r in parcourir(src, E, t0, n, rayon, fond_courant, numeros):
            enc.stdin.write(im.tobytes())
            faites = i + 1
            if av is not None:
                paires.append((numeros[i], av, im))
            premiere = premiere or time.time()               # les premières images attendent leurs voisines : elles faussent l'estimation
            if time.time() - dernier > (60 if faites > 60 else 20) and faites > 5:
                dernier = time.time()
                reste = (dernier - premiere) / (faites - 1) * (n - faites)
                print(f"image {faites} sur {n}, lumière x{nombre(r['gain'])}, encore {temps(reste)}", flush=True)
        enc.stdin.close()
        if enc.wait():
            sys.exit("l'encodage a échoué (message de ffmpeg ci-dessus)")
        # copie finale : ni métadonnées du téléphone (la position GPS en fait partie), ni signature de logiciel
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", tmp, "-map", "0", "-c", "copy", "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1",
                        "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact", "-movflags", "+faststart", sortie], check=True)
    except BrokenPipeError:
        sys.exit("l'encodage s'est arrêté (message de ffmpeg ci-dessus ; place sur le disque ?)")
    finally:
        if enc.poll() is None:
            enc.kill()
        if os.path.exists(tmp):
            os.remove(tmp)
    if paires:
        planche(paires, image)
    duree = time.time() - debut
    print(f"{sortie} : {faites} images en {temps(duree)} ({nombre(duree / max(1, faites))} s par image)" + (f"\n{image}" if paires else ""))


if __name__ == "__main__":
    main()
