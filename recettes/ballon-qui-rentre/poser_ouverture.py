"""Pose les images refaites de l'ouverture dans le cache d'assemble.py :
  - le tir (80 images) : plan large, puis cadre qui se resserre sur le panier (zoom.py), ballon corrigé ;
  - l'arrêt sur image (100 images) : gel/gel.npy.
À lancer depuis vfx/, après un premier passage d'assemble.py (qui crée les morceaux à remplacer)."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import subprocess, numpy as np, os, shutil, sys, json, hashlib
sys.path.insert(0, f"{TRAVAIL}/vfx")
import zoom
W, H = 1080, 1920; FS = W * H * 3 // 2; K0 = 27
CACHE = f"{TRAVAIL}/pieces"; SAUVE = f"{TRAVAIL}/vfx/piece"


def chemin(clip, src_t, n, z=1.0, cx=0.5, cy=0.5):
    key = json.dumps([clip, round(src_t, 4), n, z, cx, cy, None, 1.0, 0, 0, "mobius130-v1", 30])
    return f"{CACHE}/{hashlib.md5(key.encode()).hexdigest()[:16]}.mp4"


def yuv(bgr):
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                        "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-f", "rawvideo", "-"],
                       input=bgr.tobytes(), capture_output=True, check=True)
    assert len(p.stdout) == FS; return p.stdout


def encoder(images, n, out):
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}", "-r", "30", "-color_range", "tv", "-i", "-", "-an",
                            "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", "-video_track_timescale", "15360", out], stdin=subprocess.PIPE)
    for b in images: enc.stdin.write(b)
    enc.stdin.close(); assert enc.wait() == 0
    k = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", out],
                           capture_output=True, text=True).stdout.strip())
    assert k == n, (k, n)


def poser(out, cible, nom):
    assert os.path.exists(cible), f"morceau absent du cache (lancer assemble.py d'abord) : {cible}"
    bak = f"{SAUVE}/original_{os.path.basename(cible)}"
    if not os.path.exists(bak): shutil.copy2(cible, bak)
    shutil.copy2(out, cible); print(nom, "posé :", cible, os.path.getsize(cible))


def tir():
    with open(f"{SAUVE}/hook.yuv", "rb") as f:
        for k in range(80):
            b = f.read(FS); im = zoom.image(k + K0)
            yield yuv(im) if im is not None else b


N_TIR, N_GEL = 80, 100
out = f"{SAUVE}/ouverture_tir.mp4"; encoder(tir(), N_TIR, out); poser(out, chemin("120100", 0.9, N_TIR), "tir")
G = np.load(f"{TRAVAIL}/gel/gel.npy", mmap_mode="r"); assert len(G) == N_GEL
out = f"{SAUVE}/ouverture_gel.mp4"; encoder((yuv(np.asarray(G[k])) for k in range(N_GEL)), N_GEL, out); poser(out, chemin("120200", 2.6, N_GEL, 1.61, 0.5, 0.0), "arrêt sur image")
