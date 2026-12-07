"""Analyse d'une vidéo source : sondage, audio, silences, planches-contact, coupures de plan.
Usage : python3 analyze.py source.mp4 [dossier_travail]
Une vidéo de téléphone en HDR, en 4K ou à 60 i/s est signalée : la convertir d'abord avec sdr.py (même dossier), puis
relancer analyze.py sur la vidéo convertie. Le son et les silences de la source restent bons pour lancer la transcription
pendant la conversion."""
import sys, os, subprocess, json, re
from PIL import Image, ImageDraw
import sdr

src = sys.argv[1]
wd = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(src))
os.makedirs(f"{wd}/look", exist_ok=True)
info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", src],
                                 capture_output=True, text=True).stdout)
v = next(s for s in info["streams"] if s["codec_type"] == "video")
dur = float(info["format"]["duration"])
st = sdr.sonde(src)
aw, ah = sdr.taille_affichee(st)
print(f"{aw}x{ah} (à l'affichage) {v['r_frame_rate']} fps, {dur:.1f}s, {int(info['format']['size'])/1e6:.0f} MB, "
      f"{st.get('pix_fmt', '?')}, transfert {st.get('color_transfer', '?')}")
RAISONS = sdr.a_convertir(st)
ALERTE = ("\nATTENTION, vidéo à convertir avant le montage : " + ", ".join(RAISONS) + ".\n"
          f"  python3 {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sdr.py')} {src} source_sdr.mp4   (en tâche de fond)\n"
          "  puis analyze.py et le reste sur source_sdr.mp4. Sans conversion, les couleurs d'une vidéo HDR sortent fausses.\n"
          ) if RAISONS else ""
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", f"{wd}/audio16k.wav"], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-c:a", "pcm_s16le", f"{wd}/audio48k.wav"], check=True)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", f"{wd}/audio16k.wav", "-af", "silencedetect=noise=-32dB:d=0.45", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
sil = []
for m in re.finditer(r"silence_start: ([\d.]+).*?silence_duration: ([\d.]+)", r, re.S):
    sil.append((float(m.group(1)), float(m.group(1)) + float(m.group(2))))
json.dump(sil, open(f"{wd}/silences.json", "w"))
print(f"{len(sil)} silences >= 0.45 s, total {sum(b-a for a,b in sil):.1f}s")
if RAISONS:          # le reste décoderait la vidéo entière (lent en 4K 10 bits) avec de fausses couleurs
    print(ALERTE + "Son et silences prêts (transcribe.py peut tourner) ; planches et coupures de plan : sur la vidéo convertie.")
    sys.exit(0)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-vf", "scale=180:-1,select='gt(scene,0.25)',showinfo", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
scenes = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r)]
json.dump(scenes, open(f"{wd}/scenes.json", "w"))
print("coupures de plan (inserts probables) :", [round(s, 1) for s in scenes])


def sheet(step, out, start=0, count=None, scale=180):
    frames_dir = f"{wd}/look/fr_{step}"
    os.makedirs(frames_dir, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", src, "-vf", f"fps=1/{step},scale={scale}:-1"]
    if count: cmd += ["-frames:v", str(count)]
    subprocess.run(cmd + [f"{frames_dir}/%03d.png"], check=True)
    files = sorted(os.listdir(frames_dir))
    ims = [Image.open(f"{frames_dir}/{f}") for f in files]
    if not ims:
        print("planche", out, ": vidéo trop courte, rien à montrer"); return
    w, h = ims[0].size; cols = 11; rows = (len(ims) + cols - 1) // cols
    s = Image.new("RGB", (cols * w, rows * h)); d = ImageDraw.Draw(s)
    for i, im in enumerate(ims):
        s.paste(im, ((i % cols) * w, (i // cols) * h))
        d.text(((i % cols) * w + 4, (i // cols) * h + 4), f"{start + i * step:g}s", fill="yellow")
    s.save(out); print("planche", out, s.size)


sheet(10, f"{wd}/look/sheet_10s.png")
sheet(1, f"{wd}/look/sheet_first.png", 0, 22)
