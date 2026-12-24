"""Textes qui passent derrière les têtes, avec un détourage vidéo de personnes (Robust Video Matting, modèle ONNX) à la place
de u2net : u2net cherche « le » sujet de l'image et décroche dès qu'il y a deux personnes au premier plan et du monde
derrière. RVM suit les personnes d'une image à l'autre, donc le masque ne clignote plus.
Écrit les fichiers derriere_<cle>.mp4 attendus par build_serie.py, qui les reprend tels quels s'ils existent.
À préférer dès qu'il y a deux personnes à l'image. Le modèle (107 Mo) est pris une fois sur GitHub, dans ~/models/rvm.
Usage : python3 serie/derriere_rvm.py ep/plan.py [cle ...]"""
import os, sys, subprocess, importlib.util
import numpy as np, cv2, onnxruntime as ort

spec = importlib.util.spec_from_file_location("plan", sys.argv[1]); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
C = plan.C
P = plan.PLAN
WD = os.path.dirname(os.path.abspath(sys.argv[1])); OUTDIR = f"{WD}/{P.get('name', 'out')}"; os.makedirs(OUTDIR, exist_ok=True)
SRC = P["source"]; FPS = P.get("fps", 30); W, H = 1080, 1920
MODELE = os.path.expanduser("~/models/rvm/rvm_resnet50_fp32.onnx")
if not (os.path.exists(MODELE) and os.path.getsize(MODELE) > 1e6):
    os.makedirs(os.path.dirname(MODELE), exist_ok=True)
    subprocess.run(["curl", "-sSL", "-A", "Mozilla/5.0", "-o", MODELE,
                    "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_resnet50_fp32.onnx"], check=True)
CHAUFFE = 12                                   # images lues avant le texte pour amorcer la mémoire du modèle
_so = ort.SessionOptions(); _so.intra_op_num_threads = 2
SESS = ort.InferenceSession(MODELE, _so, providers=["CPUExecutionProvider"])


def masques(frames, dr=0.25):
    rec = [np.zeros([1, 1, 1, 1], np.float32)] * 4; d = np.array([dr], np.float32); out = []
    for f in frames:
        x = np.transpose(cv2.cvtColor(f, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0, (2, 0, 1))[None]
        _, pha, *rec = SESS.run(None, {"src": x, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": d})
        m = np.clip((pha[0, 0] - 0.08) / 0.84, 0, 1)
        out.append(cv2.GaussianBlur(m, (0, 0), 1.2))
    return out


def derriere(t0, t1, texte, sortie, size=200, y=430, couleur=None, op=0.92):
    couleur = couleur or C.rgb(C.COULEUR_2)
    calque = np.array(C._calque_texte(texte, size, couleur, op, C.P_XB)).astype(np.float32) / 255.0
    lh, lw = calque.shape[:2]
    f0 = int(round(t0 * FPS)); n = int(round(t1 * FPS)) - f0
    ch = min(CHAUFFE, f0); ta = (f0 - ch) / FPS
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{ta:.4f}", "-i", SRC, "-frames:v", str(n + ch),
                            "-vf", "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp,format=bgr24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    frames = []
    for _ in range(n + ch):
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3: break
        frames.append(np.frombuffer(buf, np.uint8).reshape(H, W, 3))
    dec.stdout.close(); dec.wait()
    ms = masques(frames)[ch:]; frames = frames[ch:]; n = len(frames)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                            "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "12", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", sortie], stdin=subprocess.PIPE)
    xa, xb = W + 10, -lw - 10
    for i in range(n):                             # même trajet et même dessin que charte.derriere
        p = i / max(1, n - 1); q = p + 0.5 * (p * p * (3 - 2 * p) - p)
        x = int(round(xa + (xb - xa) * q)); yy = int(round(y - lh / 2))
        fr = frames[i].astype(np.float32)
        x0, x1, y0, y1 = max(0, x), min(W, x + lw), max(0, yy), min(H, yy + lh)
        if x1 > x0 and y1 > y0:
            sub = calque[y0 - yy:y1 - yy, x0 - x:x1 - x]
            al = sub[..., 3:4] * (1.0 - ms[i][y0:y1, x0:x1, None])
            fr[y0:y1, x0:x1] = fr[y0:y1, x0:x1] * (1 - al) + sub[..., :3][..., ::-1] * 255.0 * al
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    return n / FPS


if __name__ == "__main__":
    voulu = sys.argv[2:]
    for b in P.get("behind", []):
        if voulu and b.get("cle") not in voulu: continue
        out = f"{OUTDIR}/derriere_{b['cle']}.mp4"
        d = derriere(b["t0"], b["t1"], b["texte"], out, size=b.get("size", 200), y=b.get("y", 430), couleur=C.rgb(b.get("couleur", C.COULEUR_2)))
        print(f"derrière « {b['texte']} » : {d:.2f}s -> {out}", flush=True)
