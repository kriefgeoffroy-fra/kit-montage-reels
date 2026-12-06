"""Aperçu de l'habillage d'un épisode : planche d'images aux instants donnés (montage + segments posés + barre + ASS).
Usage : apercu.py dossier_episode "t1,t2,..." sortie.jpg [colonnes] [largeur_vignette]"""
import sys, subprocess, json, os
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
EP = sys.argv[1]; times = sorted(float(x) for x in sys.argv[2].split(",")); out = sys.argv[3]
cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6; tw = int(sys.argv[5]) if len(sys.argv) > 5 else 360; th = tw * 16 // 9
ev = json.load(open(f"{EP}/ep/events.json")); MAIN = ev["main"]
ims = []
for t in times:
    n = int(round(t * 30)); t0 = max(0, n / 30 - 0.0)
    inputs = ["-ss", f"{t0:.4f}", "-t", "0.2", "-i", f"{EP}/source_edit.mov"]; fc = [f"[0:v]setpts=PTS-STARTPTS+{t0}/TB,format=yuv420p[v0]"]; cur = "v0"; idx = 1
    over = [(a, b, p) for a, b, _, p in ev["behind"]] + [(a, MAIN + 1, p) for a, p in ev["replace"]]
    for k, (a, b, p) in enumerate(over):
        if not (a <= t0 < b) or not os.path.exists(p): continue
        inputs += ["-ss", f"{t0 - a:.4f}", "-t", "0.2", "-i", p]
        fc.append(f"[{idx}:v]setpts=PTS-STARTPTS+{t0}/TB[o{k}]"); fc.append(f"[{cur}][o{k}]overlay=0:0:eof_action=pass[w{k}]"); cur = f"w{k}"; idx += 1
    inputs += ["-loop", "1", "-framerate", "30", "-i", f"{EP}/ep/bar.png"]
    fc.append(f"[{idx}:v]format=rgba[bar]"); fc.append(f"[{cur}][bar]overlay=x='-W+W*t/{ev['bar_end']:.3f}':y=0:enable='lt(t,{ev['bar_end']:.3f})':eof_action=pass:shortest=0[vb]")
    fc.append(f"[vb]ass={EP}/ep/overlay.ass:fontsdir={HERE}/polices,scale={tw}:{th}[o]")
    raw = subprocess.run(["ffmpeg", "-v", "error"] + inputs + ["-filter_complex", ";".join(fc), "-map", "[o]", "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(raw.stdout) < tw * th * 3: print("échec", t, raw.stderr.decode()[-300:]); continue
    ims.append((t, Image.frombytes("RGB", (tw, th), raw.stdout[:tw * th * 3])))
rows = (len(ims) + cols - 1) // cols
s = Image.new("RGB", (cols * tw, rows * th), "black"); d = ImageDraw.Draw(s)
for i, (t, im) in enumerate(ims):
    x, y = (i % cols) * tw, (i // cols) * th
    s.paste(im, (x, y)); d.rectangle((x, y + th - 14, x + 60, y + th), fill="black"); d.text((x + 3, y + th - 13), f"{t:.2f}s", fill="yellow")
s.save(out, quality=90); print(out, s.size, len(ims))
