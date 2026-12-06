"""Contrôle d'un rendu : métadonnées, planche-contact aux instants clés, loudness, traces de logiciel.
Usage : python3 verify.py video.mp4 "t1,t2,..." tag"""
import subprocess, sys, json, os
from PIL import Image, ImageDraw

path = sys.argv[1]
times = [float(x) for x in sys.argv[2].split(",")]
tag = sys.argv[3]
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                                 capture_output=True, text=True).stdout)
print("duration", info["format"]["duration"], "size MB", round(int(info["format"]["size"]) / 1e6, 1))
print("format tags", info["format"].get("tags"))
for s in info["streams"]:
    print(s["codec_type"], s["codec_name"], s.get("width"), s.get("height"), s.get("r_frame_rate"), s.get("sample_rate"),
          "tags:", s.get("tags"))
ims = []
for t in times:
    os.makedirs("look", exist_ok=True)
    out = f"look/{tag}_{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf", "scale=216:-1",
                    "-update", "1", out], check=True)
    ims.append((t, Image.open(out)))
w, h = ims[0][1].size
cols = min(7, len(ims)); rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, rows * h), "black")
d = ImageDraw.Draw(sheet)
for i, (t, im) in enumerate(ims):
    sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    d.text(((i % cols) * w + 4, (i // cols) * h + 4), str(t), fill="yellow")
sheet.save(f"look/{tag}_verify.png")
print("sheet", sheet.size)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
print([l.strip() for l in r.splitlines() if l.strip().startswith(("I:", "Peak:", "LRA:"))])
import re   # noms d'outils restés dans le fichier : Lavc dans le son, Lavf, signature x264, Remotion
motif, vu, reste = re.compile(rb"Lavc[0-9.]+|Lavf[0-9.]+|x264 - core [0-9]+|Made with Remotion"), set(), b""
with open(path, "rb") as fh:
    for bloc in iter(lambda: fh.read(1 << 24), b""):
        vu.update(m.group().decode() for m in motif.finditer(reste + bloc))
        reste = bloc[-24:]
print("traces de logiciel :", ", ".join(sorted(vu)) or "aucune")
