"""Planche d'images clés d'un rush sur une plage : kfsheet.py CLIP t0 t1 sortie [cols]"""
import sys, json
from rushs import dossier
from PIL import Image, ImageDraw
n, t0, t1, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
cols = int(sys.argv[5]) if len(sys.argv) > 5 else 8
T = json.load(open(f"{dossier(n)}/kf_times.json"))
sel = [(i + 1, t) for i, t in enumerate(T) if t0 <= t <= t1]
tw, th = 240, 426
rows = (len(sel) + cols - 1) // cols
s = Image.new("RGB", (cols * tw, rows * th), "black"); d = ImageDraw.Draw(s)
for k, (i, t) in enumerate(sel):
    im = Image.open(f"{dossier(n)}/kf/{i:05d}.jpg").resize((tw, th)); x, y = (k % cols) * tw, (k // cols) * th
    s.paste(im, (x, y)); d.rectangle((x, y, x + 60, y + 14), fill="black"); d.text((x + 3, y + 1), f"{t:.2f}", fill="yellow")
s.save(out); print(out, s.size, len(sel))
