"""images 4K (SDR, BGR) du plan d'ouverture pour la partie zoomée : morceau, images 39 à 98"""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import sys, subprocess
sys.path.insert(0, f"{TRAVAIL}/serie")
from rushs import src
K0, N = 39, 60
VF = ("fps=30,zscale=t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
      "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=bgr24")
cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{0.9 + K0 / 30:.4f}", "-t", f"{N / 30 + 0.6:.3f}", "-i", src("120100"), "-an", "-vf", VF, "-frames:v", str(N),
       "-f", "rawvideo", "-pix_fmt", "bgr24", f"{TRAVAIL}/vfx/piece/hook4k.bgr"]
subprocess.run(cmd, check=True)
print("fini")
