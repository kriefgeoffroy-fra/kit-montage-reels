#!/usr/bin/env python3
"""Essai de kit/eclairer.py sur des vidéos fabriquées : aucune image de personne, rien à fournir. Trois à cinq minutes sur deux
cœurs, plus le téléchargement des deux modèles la première fois.
Usage : python3 essai_eclairer.py [VIDEO]
VIDEO, facultatif : une vraie vidéo sombre où l'on voit un visage. L'essai en éclaire une seconde et vérifie que le visage monte.

À lancer après une retouche d'eclairer.py ou de sdr.py, et quand opencv, onnxruntime ou ffmpeg change de version."""
import json
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(ICI, "..", "kit")
sys.path.insert(0, KIT)
import eclairer as X  # noqa: E402

OUTIL = os.path.join(KIT, "eclairer.py")
rates = []


def verifier(nom, ok, detail=""):
    print(("ok    " if ok else "RATÉ  ") + nom + (f" : {detail}" if detail else ""), flush=True)
    if not ok:
        rates.append(nom)


def scene(w, h, n, lumiere, grain=1.0):
    """n images d'un terrain le soir : ciel, herbe, lignes blanches, une lampe, une silhouette noire ; la caméra glisse"""
    alea = np.random.default_rng(7)
    W, H = w + 80, h + 80
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    fond = np.where(y[..., None] < .45, np.float32([.10, .16, .30]) * (1.3 - y[..., None]), np.float32([.07, .15, .05]) * (.6 + y[..., None]))
    fond = np.broadcast_to(fond, (H, W, 3)).astype(np.float32).copy()
    herbe = cv2.GaussianBlur(alea.random((H, W), np.float32), (0, 0), 1.2)
    fond[int(.45 * H):] *= (.4 + 1.2 * herbe[int(.45 * H):])[..., None]
    for k in (.55, .7, .9):
        cv2.line(fond, (0, int(k * H)), (W, int((k + .04) * H)), (.55, .55, .5), max(2, h // 200))
    cv2.circle(fond, (int(.8 * W), int(.12 * H)), h // 40, (9, 8, 6), -1)
    cv2.ellipse(fond, (W // 2, int(.6 * H)), (w // 9, h // 5), 0, 0, 360, (.012, .012, .014), -1)
    for i in range(n):
        dx, dy = 40 + 25 * np.sin(i / 9), 40 + 12 * np.cos(i / 7)
        x = cv2.warpAffine(fond, np.float32([[1, 0, -dx], [0, 1, -dy]]), (w, h), borderMode=cv2.BORDER_REPLICATE) * lumiere
        yield np.maximum(x + grain * np.sqrt(np.maximum(x, 0) * 2e-4 + 1e-6) * alea.standard_normal(x.shape, np.float32), 0)


def fabriquer(sortie, images, w, h, cadence, options, son=("aac", "-b:a", "128k"), hdr=False):
    """écrit les images ; en HDR, 1 = 130 nits, comme eclairer.py les lit"""
    entree = ["-f", "rawvideo", "-pix_fmt", "gbrpf32le" if hdr else "rgb24", "-s", f"{w}x{h}", "-r", str(cadence), "-i", "pipe:0"]
    bruit = ["-f", "lavfi", "-i", "aevalsrc=0.3*random(0)*lt(mod(t\\,0.25)\\,0.03):d=20:s=48000", "-shortest", "-c:a", *son] if son else []
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", *entree, *bruit, *options, sortie], stdin=subprocess.PIPE)
    for f in images:
        p.stdin.write(np.stack([f[..., 1], f[..., 2], f[..., 0]]).astype("<f4").tobytes() if hdr else (X.coder(f) * 255 + .5).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit(f"ffmpeg n'a pas pu fabriquer {sortie}")


def sonder(f):
    s = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f], capture_output=True, text=True).stdout)
    v = next(x for x in s["streams"] if x["codec_type"] == "video")
    return v, next((x for x in s["streams"] if x["codec_type"] == "audio"), None), s


def lancer(*args):
    r = subprocess.run([sys.executable, OUTIL, *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def luminosite(f, t=.3):
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", "scale=270:-2", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(b, np.uint8).astype(np.float32)


def decalage(a, b, t0, d):
    """retard du son de b (un passage de a pris à t0), en millisecondes"""
    def son(f, t):
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vn", "-af", f"atrim={t}:{t + d},asetpts=PTS-STARTPTS", "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], capture_output=True)
        return np.frombuffer(r.stdout, np.float32)
    x, y = son(a, t0), son(b, 0)
    n = min(len(x), len(y))
    c = np.fft.irfft(np.fft.rfft(x[:n], 2 * n) * np.conj(np.fft.rfft(y[:n], 2 * n)))
    i = int(np.argmax(c))
    return -(i if i < n else i - 2 * n) / 48


def main():
    d = tempfile.mkdtemp(prefix="essai_eclairer_")
    p = lambda nom: os.path.join(d, nom)
    h264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p"]
    bt709 = ["-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709"]

    fabriquer(p("sombre.mp4"), scene(1080, 1920, 30, .12), 1080, 1920, 30, [*bt709, *h264, "-metadata", "location=+12.3456+065.4321/"])
    code, dit = lancer(p("sombre.mp4"))
    v, a, s = sonder(p("sombre_eclairee.mp4")) if code == 0 else ({}, None, {})
    verifier("une vidéo sombre sort éclairée", code == 0, dit.strip().splitlines()[-1] if code else "")
    if code == 0:
        avant, apres = luminosite(p("sombre.mp4")), luminosite(p("sombre_eclairee.mp4"))
        verifier("l'image monte", np.median(apres) > 1.35 * np.median(avant), f"{np.median(avant):.0f} puis {np.median(apres):.0f} sur 255")
        verifier("la lampe ne brûle pas plus", (apres > 250).mean() <= (avant > 250).mean() + .003)
        verifier("la silhouette noire reste noire", np.percentile(apres, 2) < 30, f"{np.percentile(apres, 2):.0f} sur 255")
        verifier("même taille, même cadence, même nombre d'images", (v["width"], v["height"], v["r_frame_rate"], v["nb_frames"]) == (1080, 1920, "30/1", "30"))
        verifier("couleurs annoncées en BT.709", (v.get("color_space"), v.get("color_transfer"), v.get("color_primaries")) == ("bt709",) * 3)
        verifier("le son est là, à sa place", a is not None and abs(decalage(p("sombre.mp4"), p("sombre_eclairee.mp4"), 0, 1)) < 1)
        texte = open(p("sombre_eclairee.mp4"), "rb").read()
        verifier("ni position GPS, ni signature d'x264", b"12.3456" not in texte and b"x264" not in texte and not any("location" in k for x in [s["format"], *s["streams"]] for k in x.get("tags", {})))
        im = cv2.imread(p("sombre_eclairee_avant_apres.jpg"))
        verifier("l'image avant/après est écrite", im is not None and im.shape[1] > 1000)
        verifier("rien ne traîne", not [f for f in os.listdir(d) if ".part" in f])

    code, dit = lancer(p("sombre.mp4"), p("passage.mp4"), "--de", "0,3", "--a", "0,8", "--force", "0,8")
    v, a, _ = sonder(p("passage.mp4")) if code == 0 else ({}, None, {})
    verifier("un passage, avec des virgules", code == 0 and v["nb_frames"] == "15", "" if code == 0 else dit.strip()[-200:])
    if code == 0:
        verifier("son du passage au même endroit", abs(decalage(p("sombre.mp4"), p("passage.mp4"), .3, .5)) < 1, f"{decalage(p('sombre.mp4'), p('passage.mp4'), .3, .5):.2f} ms")

    fabriquer(p("claire.mp4"), scene(1080, 1920, 12, 1.2, 0), 1080, 1920, 30, [*bt709, *h264])
    code, dit = lancer(p("claire.mp4"))
    verifier("une vidéo claire est laissée telle quelle", code == 3 and not os.path.exists(p("claire_eclairee.mp4")), f"code {code}")

    fabriquer(p("ancienne.avi"), scene(640, 480, 12, .12), 640, 480, 25, ["-c:v", "mpeg4", "-q:v", "3"], son=None)
    code, dit = lancer(p("ancienne.avi"), p("ancienne.mp4"))
    v, a, _ = sonder(p("ancienne.mp4")) if code == 0 else ({}, None, {})
    verifier("couchée, muette, sans couleurs annoncées", code == 0 and (v["width"], v["height"], v["r_frame_rate"]) == (640, 480, "25/1") and a is None, "" if code == 0 else dit.strip()[-200:])

    # HLG : le téléphone. zscale met les images en HLG à partir de la lumière, 1 = 130 nits
    hlg = ["-vf", "zscale=tin=linear:pin=709:min=gbr:rin=pc:t=arib-std-b67:p=2020:m=2020_ncl:r=tv:npl=130,format=yuv420p10le", "-c:v", "libx265", "-preset", "ultrafast", "-crf", "12",
           "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", "-color_trc", "arib-std-b67", "-color_primaries", "bt2020", "-colorspace", "bt2020nc"]
    fabriquer(p("hlg.mp4"), scene(1080, 1920, 24, .12), 1080, 1920, 60, hlg, hdr=True)
    code, dit = lancer(p("hlg.mp4"))
    v, a, _ = sonder(p("hlg_eclairee.mp4")) if code == 0 else ({}, None, {})
    verifier("HDR à 60 i/s : sort en SDR, 30 i/s", code == 0 and ", HDR," in dit and (v["r_frame_rate"], v["nb_frames"], v["color_transfer"]) == ("30/1", "12", "bt709"), "" if code == 0 else dit.strip()[-300:])
    if code == 0:
        ecart = abs(float(np.median(luminosite(p("hlg_eclairee.mp4"), .2))) - float(np.median(luminosite(p("sombre_eclairee.mp4"), .2))))
        verifier("même scène en HDR et en SDR, même lumière à la sortie", ecart < 8, f"{ecart:.0f} sur 255 d'écart")

    open(p("abimee.mp4"), "wb").write(open(p("sombre.mp4"), "rb").read()[:4000])
    code, dit = lancer(p("abimee.mp4"))
    verifier("un fichier abîmé : un message, pas une trace d'erreur", code == 1 and "Traceback" not in dit)

    if len(sys.argv) > 1:
        src = X.Source(sys.argv[1])
        E = X.Eclairage(src)
        vues = [(t, e) for t, e in X.analyser(src, E, 0, src.duree) if e["visages"]]
        if not vues:
            verifier("un visage dans la vidéo donnée", False)
        else:
            t = min(vues, key=lambda x: x[1]["brut"])[0]
            code, dit = lancer(sys.argv[1], p("visage.mp4"), "--de", f"{max(0, t - .5):.2f}", "--a", f"{min(src.duree, t + .5):.2f}", "--quand-meme")
            s2 = X.Source(p("visage.mp4"))
            apres = X.Eclairage(s2).observer(s2.image_cle(.5))[1]
            verifier("le visage monte à la luminosité visée", bool(apres["visages"]) and .5 * X.CIBLE < apres["brut"] < 1.8 * X.CIBLE,
                     f"{min(vues, key=lambda x: x[1]['brut'])[1]['brut']:.4f} puis {apres.get('brut', 0):.3f}, visé {X.CIBLE}")

    print("OK" if not rates else f"{len(rates)} raté(s) : " + " ; ".join(rates) + f"\nfichiers gardés dans {d}")
    if not rates:
        subprocess.run(["rm", "-r", d])
    sys.exit(bool(rates))


if __name__ == "__main__":
    main()
