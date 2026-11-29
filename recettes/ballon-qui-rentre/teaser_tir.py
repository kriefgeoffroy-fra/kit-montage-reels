"""Plan du teaser : le vrai tir, raté, dans le même cadre que l'épisode (le cadre se resserre sur le panier, sans correction),
puis la réplique du tireur et un rire hors champ. Image et son du rush, de 1,00 s à 6,07 s."""
import os
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())   # dossier de travail de la recette
import subprocess, numpy as np, sys, wave
sys.path.insert(0, f"{TRAVAIL}/vfx")
import zoom
W, H = 1080, 1920; FS = W * H * 3 // 2; K0 = 27
KA, KB = 3, 155                                     # images du morceau d'ouverture (0,90 s + k / 30)
out_v = f"{TRAVAIL}/vfx/piece/teaser_tir_v.mp4"; out = f"{TRAVAIL}/ep/teaser_tir.mov"
def yuv(bgr):
    p = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                        "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-f", "rawvideo", "-"],
                       input=bgr.tobytes(), capture_output=True, check=True)
    return p.stdout
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{W}x{H}", "-r", "30", "-color_range", "tv", "-i", "-", "-an",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", out_v], stdin=subprocess.PIPE)
with open(f"{TRAVAIL}/vfx/piece/hook.yuv", "rb") as f:
    f.seek(KA * FS)
    for k in range(KA, KB):
        b = f.read(FS); im = zoom.image(k + K0, corrige=False)
        enc.stdin.write(yuv(im) if im is not None else b)
enc.stdin.close(); assert enc.wait() == 0
a = 0.9 + KA / 30; d = (KB - KA) / 30
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out_v, "-ss", f"{a:.4f}", "-t", f"{d:.4f}", "-i", f"{TRAVAIL}/c120100/audio48k.wav",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "pcm_s16le", "-shortest", out], check=True)
print("teaser_tir.mov :", KB - KA, "images,", round(d, 3), "s, son du rush à partir de", round(a, 3))
