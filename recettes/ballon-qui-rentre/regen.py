"""images brutes du plan d'ouverture, avec exactement la chaîne de assemble.py"""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import sys, subprocess
sys.path.insert(0, f"{TRAVAIL}/serie")
from rushs import src
VF = ("fps=30,zscale=w=1080:h=1920:filter=lanczos:t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
      "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
n = 304
cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "0.9000", "-t", f"{n / 30 + 0.6:.3f}", "-i", src("120100"), "-an", "-vf", VF, "-frames:v", str(n),
       "-f", "rawvideo", "-pix_fmt", "yuv420p", f"{TRAVAIL}/vfx/piece/hook.yuv"]
subprocess.run(cmd, check=True)
print("fini")
