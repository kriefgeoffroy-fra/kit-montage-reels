"""Planche-contact d'un rendu final. Usage : planche.py video.mp4 "t1,t2,..." sortie.jpg [colonnes] [largeur]"""
import sys, subprocess
from PIL import Image, ImageDraw
v = sys.argv[1]; times = [float(x) for x in sys.argv[2].split(",")]; out = sys.argv[3]
cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6; tw = int(sys.argv[5]) if len(sys.argv) > 5 else 360; th = tw * 16 // 9
s = Image.new("RGB", (cols * tw, ((len(times) + cols - 1) // cols) * th), "black"); d = ImageDraw.Draw(s)
for i, t in enumerate(times):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", v, "-frames:v", "1", "-vf", f"scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    x, y = (i % cols) * tw, (i // cols) * th
    s.paste(Image.frombytes("RGB", (tw, th), raw), (x, y)); d.rectangle((x, y + th - 14, x + 60, y + th), fill="black"); d.text((x + 3, y + th - 13), f"{t:.2f}s", fill="yellow")
s.save(out, quality=90); print(out, s.size)
