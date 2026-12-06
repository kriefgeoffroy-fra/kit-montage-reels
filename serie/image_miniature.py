"""Image de la miniature, prise en 4K dans un rush et nettoyée : couleurs corrigées par une table de couleur (.cube), taches de couleur
lissées (sur un visage très éclairé, la compression du téléphone laisse des aplats), netteté rendue.
Usage : python3 ep/image_miniature.py RUSH SECONDES TABLE.cube SORTIE.png"""
import sys, os, subprocess
import numpy as np, cv2
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "serie"))
from rushs import src

clip, t, lut, out = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
W, H = 2160, 3840
raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.4f}", "-i", src(clip), "-frames:v", "1", "-vf",
                      f"zscale=filter=lanczos,format=gbrp16le,lut3d=file={lut}:interp=tetrahedral", "-pix_fmt", "rgb48le", "-f", "rawvideo", "-"],
                     capture_output=True, check=True).stdout
im = np.frombuffer(raw, dtype="<u2").reshape(H, W, 3).astype(np.float32) / 65535.0
ycc = cv2.cvtColor(im, cv2.COLOR_RGB2YCrCb)
y, cr, cb = ycc[..., 0], ycc[..., 1], ycc[..., 2]
# couleur : lissage qui respecte les contours (guidé par la luminance), les aplats de compression disparaissent
guide = cv2.GaussianBlur(y, (0, 0), 1.0)
cr = cv2.ximgproc.guidedFilter(guide, cr, 14, 4e-4); cb = cv2.ximgproc.guidedFilter(guide, cb, 14, 4e-4)
# luminance : léger débruitage qui garde les contours, puis netteté
y8 = cv2.bilateralFilter(y, 7, 0.035, 2.2)
y2 = y8 + 0.55 * (y8 - cv2.GaussianBlur(y8, (0, 0), 2.0))
res = cv2.cvtColor(np.dstack([np.clip(y2, 0, 1), cr, cb]), cv2.COLOR_YCrCb2RGB)
cv2.imwrite(out, cv2.cvtColor((np.clip(res, 0, 1) * 65535.0 + 0.5).astype(np.uint16), cv2.COLOR_RGB2BGR))
print("écrit", out)
