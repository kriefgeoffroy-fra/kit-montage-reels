"""Boîte à outils montage : overlays ASS, texte derrière le sujet, bruitages (sons réels du dépôt, synthèse en secours)."""
import os, math, subprocess, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1920
FPS = 30
def _font_dir():
    for d in ("/usr/share/fonts/opentype/inter", os.path.expanduser("~/.fonts")):
        if os.path.exists(f"{d}/InterDisplay-Black.otf"):
            return d
    return ""


FONT_DIR = _font_dir()
_F = bool(FONT_DIR)
_DV = "/usr/share/fonts/truetype/dejavu"
F_BLACK = f"{FONT_DIR}/InterDisplay-Black.otf" if _F else f"{_DV}/DejaVuSans-Bold.ttf"
F_XBOLD = f"{FONT_DIR}/InterDisplay-ExtraBold.otf" if _F else F_BLACK
F_SEMI = f"{FONT_DIR}/Inter-SemiBold.otf" if _F else f"{_DV}/DejaVuSans.ttf"
F_MED = f"{FONT_DIR}/Inter-Medium.otf" if _F else F_SEMI
FONTS_DIR_ASS = FONT_DIR if _F else _DV

# Charte : couleurs de l'habillage, en hexadécimal sans #. Lues dans charte.json (à côté de ce fichier), ou dans le
# fichier donné par la variable KIT_CHARTE, ou par le plan ("charte": "ma_charte.json", lu par build.py).
CHARTE_DEFAUT = {"fond": "15171C", "accent": "3EC6FF", "texte": "FFFFFF", "tampon": "E63946", "papier": "FAF7F0"}
C = dict(CHARTE_DEFAUT)
WHITE = "FFFFFF"


def charger_charte(chemin=None):
    """Met à jour C depuis un fichier JSON ; une couleur absente du fichier garde sa valeur."""
    chemin = chemin or os.environ.get("KIT_CHARTE") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "charte.json")
    try:
        data = json.load(open(chemin, encoding="utf-8"))
    except (OSError, ValueError):
        return C
    for k, v in data.items():
        if k in CHARTE_DEFAUT:
            C[k] = str(v).lstrip("#").upper()
    return C


def rgb(hexrgb):
    """"3EC6FF" -> (62, 198, 255)"""
    return tuple(int(hexrgb[i:i + 2], 16) for i in (0, 2, 4))


charger_charte()

_font_cache = {}


def pil_font(path, size):
    key = (path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]


def text_w(text, path, size):
    f = pil_font(path, size)
    b = f.getbbox(text)
    return b[2] - b[0]


def wrap(text, path, size, maxw):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_w(t, path, size) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ------------------------------------------------------------------ ASS
def ts(t):
    t = max(0.0, t)
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def col(hexrgb):
    r, g, b = hexrgb[0:2], hexrgb[2:4], hexrgb[4:6]
    return f"&H00{b}{g}{r}&".upper()


def alpha(a):  # a in 0..1 opacity
    return f"&H{int(round((1 - a) * 255)):02X}&"


def rrect(w, h, r):
    """Rounded rect drawing (ASS), origin top-left."""
    k = 0.5523 * r
    return (f"m {r} 0 l {w - r} 0 b {w - r + k} 0 {w} {r - k} {w} {r} "
            f"l {w} {h - r} b {w} {h - r + k} {w - r + k} {h} {w - r} {h} "
            f"l {r} {h} b {r - k} {h} 0 {h - r + k} 0 {h - r} "
            f"l 0 {r} b 0 {r - k} {r - k} 0 {r} 0")


class Ass:
    def __init__(self):
        self.ev = []
        self.styles = {
            # name: (fontname, size, primary, outline, shadow, bold)
            "Big": ("Inter Display Black" if _F else "DejaVu Sans", 90, WHITE, 0, 0),
            "Lt": ("Inter Display ExtraBold" if _F else "DejaVu Sans", 64, WHITE, 0, 0),
            "Cap": ("Inter Display ExtraBold" if _F else "DejaVu Sans", 66, WHITE, 6, 0),
            "Small": ("Inter SemiBold" if _F else "DejaVu Sans", 40, WHITE, 0, 0),
            "Tag": ("Inter SemiBold" if _F else "DejaVu Sans", 34, WHITE, 0, 0),
            "Draw": ("Inter SemiBold" if _F else "DejaVu Sans", 20, WHITE, 0, 0),
        }

    def add(self, t0, t1, text, style="Lt", layer=1):
        self.ev.append((layer, t0, t1, style, text))

    def header(self):
        s = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
             "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
             "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
             "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
             "Alignment, MarginL, MarginR, MarginV, Encoding"]
        for name, (font, size, prim, outl, shad) in self.styles.items():
            s.append(f"Style: {name},{font},{size},{col(prim)},{col(prim)},&H00000000,&H80000000,"
                     f"0,0,0,0,100,100,0,0,1,{outl},{shad},5,0,0,0,1")
        s += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
        return "\n".join(s) + "\n"

    def write(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.header())
            for layer, t0, t1, style, text in sorted(self.ev, key=lambda e: (e[1], e[0])):
                f.write(f"Dialogue: {layer},{ts(t0)},{ts(t1)},{style},,0,0,0,,{text}\n")

    # ---------- building blocks
    def box(self, t0, t1, x, y, w, h, color=None, op=0.86, r=22, layer=0, fadein=0.25, fadeout=0.2,
            slide=0, extra=""):
        color = color or C["fond"]
        mv = f"\\move({x},{y + slide},{x},{y},0,{int(fadein * 1000)})" if slide else f"\\pos({x},{y})"
        self.ev.append((layer, t0, t1, "Draw",
                        f"{{\\an7{mv}\\1c{col(color)}\\1a{alpha(op)}\\bord0\\shad0"
                        f"\\fad({int(fadein * 1000)},{int(fadeout * 1000)}){extra}\\p1}}{rrect(w, h, r)}{{\\p0}}"))

    def rect(self, t0, t1, x, y, w, h, color=None, op=1.0, layer=0, fadein=0.25, fadeout=0.2, slide=0, extra=""):
        color = color or C["accent"]
        mv = f"\\move({x},{y + slide},{x},{y},0,{int(fadein * 1000)})" if slide else f"\\pos({x},{y})"
        self.ev.append((layer, t0, t1, "Draw",
                        f"{{\\an7{mv}\\1c{col(color)}\\1a{alpha(op)}\\bord0\\shad0"
                        f"\\fad({int(fadein * 1000)},{int(fadeout * 1000)}){extra}\\p1}}m 0 0 l {w} 0 l {w} {h} l 0 {h}{{\\p0}}"))

    def text(self, t0, t1, x, y, text, style="Lt", size=None, color=None, an=5, fadein=0.25, fadeout=0.2,
             slide=0, layer=1, extra=""):
        color = color or C["texte"]
        tags = f"\\an{an}"
        tags += f"\\move({x},{y + slide},{x},{y},0,{int(fadein * 1000)})" if slide else f"\\pos({x},{y})"
        if size:
            tags += f"\\fs{size}"
        tags += f"\\1c{col(color)}"
        tags += f"\\fad({int(fadein * 1000)},{int(fadeout * 1000)})" + extra
        self.ev.append((layer, t0, t1, style, f"{{{tags}}}{text}"))

    # ---------- composed elements
    def lower_third(self, t0, t1, text, y=1470, size=62, maxw=880, accent=None, color=None):
        accent = accent or C["accent"]; color = color or C["texte"]
        lines = wrap(text, F_XBOLD, size, maxw)
        lw = max(text_w(l, F_XBOLD, size) for l in lines)
        lh = int(size * 1.18)
        padx, pady = 44, 26
        bw = lw + 2 * padx + 18
        bh = len(lines) * lh + 2 * pady
        x = (W - bw) // 2
        by = y - bh // 2
        self.box(t0, t1, x, by, bw, bh, slide=36)
        self.rect(t0, t1, x, by + 18, 10, bh - 36, color=accent, slide=36, layer=1)
        body = "\\N".join(lines)
        self.text(t0, t1, x + padx + 18 + lw // 2, y, body, style="Lt", size=size, color=color, slide=36, layer=2)

    def stack(self, items, t_end, x=90, y0=1300, size=54, gap=None):
        """items: list of (text, t_start). Each pops in from the left and stays until t_end."""
        gap = gap or int(size * 1.55)
        for i, (text, t) in enumerate(items):
            y = y0 + i * gap
            lw = text_w(text, F_XBOLD, size)
            bh = int(size * 1.35)
            bw = lw + 56
            self.box(t, t_end, x, y - bh // 2, bw, bh, r=14, fadein=0.18, fadeout=0.2,
                     extra=f"\\fscx100\\fscy100")
            self.rect(t, t_end, x, y - bh // 2 + 10, 8, bh - 20, fadein=0.18, fadeout=0.2, layer=1)
            self.text(t, t_end, x + 36, y, text, style="Lt", size=size, an=4, fadein=0.18, fadeout=0.2, layer=2)

    def tag(self, t0, t1, text, x=60, y=205, size=34):
        lw = text_w(text, F_SEMI, size)
        bh = 58
        bw = lw + 78
        self.box(t0, t1, x, y, bw, bh, op=0.78, r=29, fadein=0.3, fadeout=0.3)
        # point de couleur
        self.ev.append((1, t0, t1, "Draw",
                        f"{{\\an7\\pos({x + 24},{y + 20})\\1c{col(C['accent'])}\\bord0\\shad0\\fad(300,300)\\p1}}"
                        f"m 9 0 b 14 0 18 4 18 9 b 18 14 14 18 9 18 b 4 18 0 14 0 9 b 0 4 4 0 9 0{{\\p0}}"))
        self.text(t0, t1, x + 52, y + bh // 2 + 1, text, style="Tag", size=size, an=4, fadein=0.3, fadeout=0.3, layer=2)

    def flash(self, t, dur=0.32, op=0.9):
        self.ev.append((5, t, t + dur, "Draw",
                        f"{{\\an7\\pos(0,0)\\1c&HFFFFFF&\\1a{alpha(op)}\\bord0\\shad0\\fad(0,{int(dur * 1000) - 20})\\p1}}"
                        f"m 0 0 l {W} 0 l {W} {H} l 0 {H}{{\\p0}}"))

    def stamp(self, t0, t1, line1, line2, cx=540, cy=860, rot=-9):
        bw, bh = 840, 240
        pop = "\\fscx150\\fscy150\\t(0,130,\\fscx100\\fscy100)"
        base = f"\\an5\\pos({cx},{cy})\\org({cx},{cy})\\frz{rot}\\fad(60,250)"
        self.ev.append((6, t0, t1, "Draw", f"{{{base}{pop}\\1c{col(C['papier'])}\\bord0\\shad0\\p1}}{rrect(bw, bh, 18)}{{\\p0}}"))
        self.ev.append((6, t0, t1, "Draw", f"{{{base}{pop}\\1a&HFF&\\3c{col(C['tampon'])}\\bord8\\shad0\\p1}}{rrect(bw - 18, bh - 18, 14)}{{\\p0}}"))
        self.ev.append((6, t0, t1, "Draw", f"{{{base}{pop}\\1a&HFF&\\3c{col(C['tampon'])}\\bord3\\shad0\\p1}}{rrect(bw - 46, bh - 46, 10)}{{\\p0}}"))
        self.ev.append((7, t0, t1, "Big", f"{{\\an5\\pos({cx},{cy - 34})\\org({cx},{cy})\\frz{rot}\\fad(60,250){pop}\\fs78\\1c{col(C['tampon'])}\\bord0\\shad0}}{line1}"))
        self.ev.append((7, t0, t1, "Lt", f"{{\\an5\\pos({cx},{cy + 52})\\org({cx},{cy})\\frz{rot}\\fad(60,250){pop}\\fs50\\1c{col(C['tampon'])}\\bord0\\shad0}}{line2}"))


# ------------------------------------------------------------------ text behind subject
def smoothstep(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def render_text_layer(text, size, color=(255, 255, 255), op=0.93):
    f = pil_font(F_BLACK, size)
    b = f.getbbox(text)
    tw, th = b[2] - b[0], b[3] - b[1]
    pad = 40
    img = Image.new("RGBA", (tw + 2 * pad, th + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # shadow
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad - b[0] + 6, pad - b[1] + 10), text, font=f, fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    img = Image.alpha_composite(img, sh)
    d = ImageDraw.Draw(img)
    d.text((pad - b[0], pad - b[1]), text, font=f, fill=color + (int(255 * op),))
    return img, tw


def render_behind_segment(video, t0, t1, text, out_path, size=200, y_center=430, mask_fn=None,
                          color=(255, 255, 255), fps=FPS, speed_profile="smooth", y_drift=0):
    """Composite moving text behind the person for [t0,t1] of `video`; writes an mp4 segment."""
    import cv2
    layer, tw = render_text_layer(text, size, color)
    lw, lh = layer.size
    layer_np = np.array(layer).astype(np.float32) / 255.0  # RGBA
    cap = cv2.VideoCapture(video)
    f0 = int(round(t0 * fps)); f1 = int(round(t1 * fps))
    n = f1 - f0
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    frames = []
    for i in range(n):
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    n = len(frames)
    # masks every 2nd frame, interpolated
    masks = [None] * n
    for i in range(0, n, 2):
        masks[i] = mask_fn(frames[i])
    for i in range(1, n, 2):
        a = masks[i - 1]; b = masks[i + 1] if i + 1 < n else masks[i - 1]
        masks[i] = (a + b) * 0.5
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", out_path],
                           stdin=subprocess.PIPE)
    x_start = W + 10
    x_end = -lw - 10
    for i in range(n):
        p = i / max(1, n - 1)
        q = p + 0.5 * (smoothstep(p) - p) if speed_profile == "smooth" else p
        x = int(round(x_start + (x_end - x_start) * q))
        y = int(round(y_center - lh / 2 + y_drift * (p - 0.5)))
        fr = frames[i].astype(np.float32)
        # paste region
        xs0, xs1 = max(0, x), min(W, x + lw)
        ys0, ys1 = max(0, y), min(H, y + lh)
        if xs1 > xs0 and ys1 > ys0:
            lx0, ly0 = xs0 - x, ys0 - y
            sub = layer_np[ly0:ly0 + (ys1 - ys0), lx0:lx0 + (xs1 - xs0)]
            a = sub[..., 3:4] * (1.0 - masks[i][ys0:ys1, xs0:xs1, None])
            rgb = sub[..., :3][..., ::-1] * 255.0  # to BGR
            region = fr[ys0:ys1, xs0:xs1]
            fr[ys0:ys1, xs0:xs1] = region * (1 - a) + rgb * a
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    enc.stdin.close(); enc.wait()
    return n / fps


# ------------------------------------------------------------------ SFX
def synth_boom(sr=48000, dur=1.5, gain=0.9):
    t = np.arange(int(dur * sr)) / sr
    f = 72 * np.exp(-t * 1.6) + 34
    ph = 2 * np.pi * np.cumsum(f) / sr
    env = np.exp(-t * 2.6)
    sub = np.sin(ph) * env
    # short noisy transient, low-passed by simple moving average
    rng = np.random.default_rng(3)
    nz = rng.standard_normal(len(t)) * np.exp(-t * 22) * 0.35
    k = np.ones(48) / 48
    nz = np.convolve(nz, k, mode="same")
    s = (sub + nz) * gain
    s = np.tanh(s * 1.3) / np.tanh(1.3)
    return s.astype(np.float32)


def synth_whoosh(sr=48000, dur=0.55, gain=0.35):
    n = int(dur * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(7)
    nz = rng.standard_normal(n)
    # band-pass by FFT with a sweeping centre frequency approximated by two static bands blended
    spec = np.fft.rfft(nz)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    band = np.exp(-((np.log(freqs + 1) - np.log(1400)) ** 2) / (2 * 0.55 ** 2))
    nz = np.fft.irfft(spec * band, n)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2
    s = nz / (np.max(np.abs(nz)) + 1e-9) * env * gain
    return s.astype(np.float32)


def synth_pop(sr=48000, gain=0.5):
    t = np.arange(int(0.12 * sr)) / sr
    f = 900 * np.exp(-t * 40) + 180
    ph = 2 * np.pi * np.cumsum(f) / sr
    s = np.sin(ph) * np.exp(-t * 38) * gain
    return s.astype(np.float32)


SFX_DIR = os.environ.get("SFX_DIR") or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sfx"))
# sons réels calés sur leur impact, pas sur leur début ; une montée, sur l'instant où elle arrive
IMPACTS = ("boom", "pop", "tampon", "toc", "verre", "clic", "obturateur", "feutre", "interrupteur", "ping", "rebond", "tic", "montee")


def load_real_sfx(sr=48000, noms=None):
    """Bruitages réels du dossier sfx du kit (décrits dans sons.json) ; {} s'ils manquent.
    noms : dict facultatif, rempli rôle -> noms de fichier dans l'ordre des variantes (journal des bruitages)."""
    try:
        cat = json.load(open(f"{SFX_DIR}/sons.json", encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    bank = {}
    for s in cat.get("sons", []):
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{SFX_DIR}/{s['fichier']}", "-f", "f32le", "-ac", "2",
                              "-ar", str(sr), "-"], capture_output=True).stdout
        if pcm:
            x = np.frombuffer(pcm, np.float32).reshape(-1, 2) * s.get("gain", 1.0)
            bank.setdefault(s["role"], []).append((x, s.get("attaque", 0.0) if s["role"] in IMPACTS else 0.0))
            if noms is not None:
                noms.setdefault(s["role"], []).append(s["fichier"])
    return bank


def build_sfx_track(events, total_dur, sr=48000, journal=None):
    """events: list of (time, kind, gain), kind = boom, whoosh, pop, tampon ou rôle ajouté au dossier sfx. Sons réels de
    SFX_DIR, variantes en alternance, impact calé sur l'instant demandé ; synthèse si le dossier manque.
    journal : liste facultative qui reçoit un repère par son posé (write_journal l'écrit).
    Returns stereo int16 array."""
    out = np.zeros((int(total_dur * sr) + sr, 2), np.float32)
    noms = {}
    real = load_real_sfx(sr, noms)
    print("SFX :", ", ".join(f"{k} x{len(v)}" for k, v in real.items()) if real else f"synthèse (rien dans {SFX_DIR})")
    synth = {"boom": synth_boom, "whoosh": synth_whoosh, "pop": synth_pop}
    used = {}
    for t, kind, g in events:
        variants = real.get(kind) or (real.get("pop") if kind == "tampon" else None)
        fichier = None
        if variants:
            k = used.get(kind, 0) % len(variants)
            s, lead = variants[k]
            used[kind] = used.get(kind, 0) + 1
            fichier = noms[kind if real.get(kind) else "pop"][k]
        else:
            m = synth.get(kind, synth_pop)(sr)
            s, lead = np.stack([m, m], axis=1), 0.0
        i0 = int(round((t - lead) * sr))
        a, i0 = max(0, -i0), max(0, i0)
        n = max(0, min(len(s) - a, len(out) - i0))
        out[i0:i0 + n] += s[a:a + n] * g
        if journal is not None:
            r = {"t": round(float(t), 4), "role": kind, "fichier": fichier,
                 "dossier": os.path.abspath(SFX_DIR) if fichier else None, "ancre": round(float(lead), 4), "gain": g}
            if not fichier:
                r["synthese"] = True
            journal.append(r)
    out = np.clip(out, -1, 1)
    return (out * 32767).astype(np.int16)


JOURNAL_NOTE = ("Journal des bruitages posés, lu par outils/oreilles.py synchro : un repère par son. t : instant "
                "de l'image (s) où tombe l'ancre du son ; ancre : instant de cette ancre dans l'extrait du fichier (l'impact "
                "d'un boom, d'un pop, d'un tampon ou d'un toc ; 0 pour un son posé par son début) ; debut et fin : l'extrait.")


def write_journal(path, reperes, etape, reprendre=None):
    """Écrit le journal des bruitages à côté d'une vidéo (NOM.bruitages.json). reprendre : journal d'une étape
    précédente, dans le même temps, dont les repères sont gardés."""
    anciens = []
    if reprendre and os.path.exists(reprendre):
        anciens = json.load(open(reprendre, encoding="utf-8")).get("reperes", [])
    reps = anciens + [dict(r, etape=r.get("etape", etape)) for r in reperes]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"note": JOURNAL_NOTE, "reperes": sorted(reps, key=lambda r: r["t"])}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


def write_wav(path, data, sr=48000):
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(data.shape[1]); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(data.tobytes())
