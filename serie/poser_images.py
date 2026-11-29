"""Pose une suite d'images refaites (fichier .npy, BGR 1080x1920) à la place d'un morceau du cache d'assemble.py :
arrêt sur image, affiche plein écran, plan retouché. Le segment garde sa place et son son dans edl.py, seule son image change.
Usage : python3 serie/poser_images.py images.npy RUSH début_source nb_images [zoom cx cy]
  Les valeurs sont celles du segment dans edl.py : clip, a, nombre d'images (durée x 30), puis v=dict(z, cx, cy).
  Sans recadrage, ne rien mettre (1.0 0.5 0.5).
Ordre : assemble.py une première fois (il crée le morceau), ce script, assemble.py de nouveau (il reprend le morceau posé).
Le morceau d'origine est gardé dans pieces/originaux. Ne vaut pas pour un segment avec zoom progressif (z1), ralenti ou table de couleur.
Pour une image qui n'existe dans aucun rush (affiche, arrêt sur image), donner au segment un bout de rush d'ambiance et un zoom
qui ne sert nulle part ailleurs (1.61, 1.62...) : la clé du cache reste unique. Exemple complet : recettes/ballon-qui-rentre."""
import subprocess, numpy as np, os, shutil, sys, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from rushs import TRAVAIL

W, H, FPS, VF_VER = 1080, 1920, 30, "mobius130-v1"        # comme assemble.py
CACHE = f"{TRAVAIL}/pieces"; SAUVE = f"{CACHE}/originaux"; os.makedirs(SAUVE, exist_ok=True)
if len(sys.argv) < 5: sys.exit(__doc__)
npy, clip, src_t, n = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
z, cx, cy = (float(v) for v in sys.argv[5:8]) if len(sys.argv) >= 8 else (1.0, 0.5, 0.5)
key = json.dumps([clip, round(src_t, 4), n, z, cx, cy, None, 1.0, 0, 0, VF_VER, FPS])
cible = f"{CACHE}/{hashlib.md5(key.encode()).hexdigest()[:16]}.mp4"
assert os.path.exists(cible), f"morceau absent du cache (lancer assemble.py d'abord, et vérifier les valeurs du segment) : {cible}"
G = np.load(npy, mmap_mode="r"); assert G.shape == (n, H, W, 3), (G.shape, n)
out = f"{SAUVE}/pose_{os.path.basename(npy).replace('.npy', '')}.mp4"
conv = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-frames:v", str(n),
                         "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                         "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", "-video_track_timescale", "15360", out], stdin=subprocess.PIPE)
for k in range(n): conv.stdin.write(np.asarray(G[k]).tobytes())
conv.stdin.close(); assert conv.wait() == 0
k = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip())
assert k == n, (k, n)
bak = f"{SAUVE}/original_{os.path.basename(cible)}"
if not os.path.exists(bak): shutil.copy2(cible, bak)
shutil.copy2(out, cible); print("posé :", cible, os.path.getsize(cible))
