"""Préparation d'un rush : son 16 et 48 kHz, vignettes de ses images clés et planches pour le regarder.
Usage : prep.py ID [pas_en_s]   (dossiers : voir rushs.py)"""
import sys, os, subprocess, re, json, math
from PIL import Image, ImageDraw
from rushs import src, dossier, TRAVAIL
n = sys.argv[1]; step = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
wd = dossier(n); os.makedirs(f"{wd}/kf", exist_ok=True); os.makedirs(f"{TRAVAIL}/look", exist_ok=True); S = src(n)
if not os.path.exists(f"{wd}/audio16k.wav"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", S, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", f"{wd}/audio16k.wav"], check=True)
if not os.path.exists(f"{wd}/audio48k.wav"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", S, "-vn", "-ar", "48000", "-c:a", "pcm_s16le", f"{wd}/audio48k.wav"], check=True)
VF = ("scale=270:480:flags=bilinear,zscale=t=linear:npl=130,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=mobius:desat=0,"
      "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,showinfo")
r = subprocess.run(["ffmpeg", "-hide_banner", "-y", "-skip_frame", "nokey", "-i", S, "-an", "-vf", VF, "-fps_mode", "passthrough",
                    "-q:v", "4", f"{wd}/kf/%05d.jpg"], capture_output=True, text=True).stderr
times = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r)]
json.dump(times, open(f"{wd}/kf_times.json", "w"))
print(n, len(times), "images clés, écart moyen", round((times[-1] - times[0]) / max(1, len(times) - 1), 3), "s")
# planches : une vignette tous les `step` s
sel, last = [], -1e9
for i, t in enumerate(times):
    if t - last >= step - 1e-3: sel.append((i + 1, t)); last = t
cols, rows, tw, th = 12, 4, 160, 284
per = cols * rows
for s in range(0, len(sel), per):
    chunk = sel[s:s + per]
    sheet = Image.new("RGB", (cols * tw, math.ceil(len(chunk) / cols) * th), "black"); d = ImageDraw.Draw(sheet)
    for k, (idx, t) in enumerate(chunk):
        im = Image.open(f"{wd}/kf/{idx:05d}.jpg").resize((tw, th))
        x, y = (k % cols) * tw, (k // cols) * th
        sheet.paste(im, (x, y)); d.rectangle((x, y, x + 46, y + 13), fill="black"); d.text((x + 3, y + 1), f"{t:.0f}s", fill="yellow")
    out = f"{TRAVAIL}/look/{n}_sheet{s // per + 1}.png"; sheet.save(out); print("planche", out, sheet.size)
