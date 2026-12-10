"""Rendu d'un épisode de série : variante de kit/build.py à la charte de la série (serie.json).
Différences avec le kit : polices Poppins et Anton, sous-titres Poppins (mot courant à la couleur 2), textes qui passent
derrière les têtes (couleur, hauteur et taille par texte), signature de fin en vagues (fin.py) rendue à part et posée sur le
dernier plan, barre de progression aux couleurs de la série. Le plan est déjà dans le temps du montage (pas de section "cut").
Musique : plan["musique"], une liste d'extraits d'un titre qui joue seul (une trend, un générique). Chaque extrait est un
dictionnaire : fichier (mp3 ou wav), debut et fin (secondes du titre), t (instant du montage où tombe l'ancre), ancre (secondes
après debut : l'entrée du groupe, un mot ; 0 par défaut, l'extrait part à t), lufs (sonie visée, -14 par défaut) ou gain
(multiplicateur), mesure=(a, b) (passage du titre sur lequel la sonie est mesurée, l'extrait entier par défaut), db (décalage
en dB après ce calage : -9 pour une introduction qui joue sous une voix), fondu_in et fondu_out (secondes). L'extrait est posé après la mise à niveau de la voix, à sa vitesse et à sa hauteur d'origine ; il est
écrit à part dans <name>/musique.wav et entre dans le journal des bruitages.
Usage : python3 build_serie.py plan.py [behind|fin|ass|all]
  behind : calcule les textes derrière les têtes et la signature de fin (le plus long, à lancer tôt) ; fin : la signature seule ;
  ass : écrit l'habillage (overlay.ass), les bruitages et events.json, de quoi lancer apercu.py ; all : tout, puis le rendu."""
import os, sys, subprocess, json, hashlib, importlib.util, re, wave
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.join(HERE, "..", "kit")
sys.path.insert(0, KIT); sys.path.insert(0, HERE)
from vidlib import Ass, col, W, H, build_sfx_track, write_wav, write_journal
from captions import apply as cap_apply, cards
from PIL import Image
import charte as C

spec = importlib.util.spec_from_file_location("plan", sys.argv[1]); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
P = plan.PLAN
WD = os.path.dirname(os.path.abspath(sys.argv[1]))
stage = sys.argv[2] if len(sys.argv) > 2 else "all"
OUTDIR = f"{WD}/{P.get('name', 'out')}"; os.makedirs(OUTDIR, exist_ok=True)
FPS = P.get("fps", 30)
SRC = P["source"]
DUR = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", SRC], capture_output=True, text=True).stdout)
MAIN = TOTAL = P.get("clip_end", DUR)
m = lambda t: t

# ---------------- textes derrière les têtes : dict(t0, t1, texte, size, y, couleur)
BEHIND = []
for b in P.get("behind", []):
    key = hashlib.md5(json.dumps([b["t0"], b["t1"], b["texte"], b.get("size", 200), b.get("y", 430), b.get("couleur", C.COULEUR_2), os.path.getmtime(SRC)]).encode()).hexdigest()[:10]
    BEHIND.append(dict(b, out=f"{OUTDIR}/derriere_{b.get('cle') or key}.mp4"))
# ---------------- signature de fin : plan["fin"] = dict(t0=instant du montage où elle démarre, dur=durée), rendue une fois par montage
FINP = P.get("fin")
FIN_MP4 = f"{OUTDIR}/fin.mp4"
if FINP and stage in ("behind", "fin", "all"):
    cle = json.dumps([FINP["t0"], FINP.get("dur"), os.path.getmtime(SRC)])
    if not (os.path.exists(FIN_MP4) and os.path.exists(FIN_MP4 + ".cle") and open(FIN_MP4 + ".cle").read() == cle):
        import fin as FIN_SERIE
        d = FIN_SERIE.rendre(SRC, FINP["t0"], FINP.get("dur", round(MAIN - FINP["t0"], 4)), FIN_MP4, fps=FPS)
        open(FIN_MP4 + ".cle", "w").write(cle); print(f"signature de fin : {d:.2f}s", flush=True)
    if stage == "fin": sys.exit(0)

if stage in ("behind", "all"):
    from segment import person_mask
    for b in BEHIND:
        if os.path.exists(b["out"]) and os.path.getsize(b["out"]) > 1000: continue
        d = C.derriere(SRC, b["t0"], b["t1"], b["texte"], b["out"], size=b.get("size", 200), y=b.get("y", 430),
                       couleur=C.rgb(b.get("couleur", C.COULEUR_2)), mask_fn=person_mask, fps=FPS)
        print(f"derrière « {b['texte']} » : {d:.2f}s", flush=True)
    if stage == "behind": sys.exit(0)

# ---------------- overlays ASS
a = C.installer(Ass())
if P.get("captions"):
    words = cap_apply(json.load(open(f"{WD}/words.json")), P.get("corrections", []), P.get("nocap", []))
    LOW = [tuple(x) for x in P.get("captions_low", [])]; UP = [tuple(x) for x in P.get("captions_up", [])]
    CS = P.get("caption_px", 58); FCAP = P.get("caption_font", C.P_XB); HL = P.get("caption_hl", C.COULEUR_2)
    ALL = cards(words)
    for ci, card in enumerate(ALL):
        wo = [(w["w"], w["s"], w["e"]) for w in card]
        nxt = ALL[ci + 1][0]["s"] if ci + 1 < len(ALL) else 1e9
        lines, cur = [], []
        for txt, s, e in wo:
            if cur and C.larg(" ".join(cur + [txt]), FCAP, CS) > 900: lines.append(cur); cur = [txt]
            else: cur.append(txt)
        if cur: lines.append(cur)
        starts = [s for _, s, _ in wo]; c0 = starts[0]; c1 = min(wo[-1][2] + 0.25, nxt - 0.01)
        for stop in P.get("caption_stops", []):                       # coupe franche : le sous-titre s'arrête avec le plan
            if c0 < stop < c1: c1 = stop - 0.02
        y = P.get("caption_y", 1400)
        if any(u0 <= c0 <= u1 for u0, u1 in UP): y = P.get("caption_y_up", 360)
        elif any(u0 <= c0 <= u1 for u0, u1 in LOW): y = P.get("caption_y_low", C.Y_SOUS_TITRES_CARTON)   # au-dessus du carton de nom
        for j in range(len(wo)):
            t0 = starts[j] if j > 0 else c0; t1 = starts[j + 1] if j + 1 < len(wo) else c1
            if t1 <= t0 + 0.02: continue
            parts, idx = [], 0
            for ln in lines:
                seg = []
                for t in ln:
                    seg.append(f"{{\\1c{col(HL)}}}{t}{{\\1c{col(C.BLANC)}}}" if idx == j else t); idx += 1
                parts.append(" ".join(seg))
            pop = "\\fscx94\\fscy94\\t(0,90,\\fscx100\\fscy100)" if j == 0 else ""
            a.ev.append((3, t0, t1, "Cap", f"{{\\an5\\pos(540,{y})\\fs{C.fs(FCAP, CS)}\\3c{col(C.ENCRE)}\\bord6\\shad3\\4c{col(C.ENCRE)}\\4a&H60&{pop}}}{'\\N'.join(parts)}"))

sfx = [(b["t0"] + 0.25, "whoosh", 0.28) for b in BEHIND]
for t, kind, g in P.get("sfx", []): sfx.append((t, kind, g))
if hasattr(plan, "extra"): plan.extra(a, m, MAIN, TOTAL)
if P.get("ass_709", True): C.compenser_ass(a)          # couleurs de la charte justes à l'image (voir charte.pour_ass) ; "ass_709": False pour refaire à l'identique un rendu d'avant cette correction (10/12/2026)
ASS = f"{OUTDIR}/overlay.ass"; a.write(ASS)
JOURNAL = []                                                # repères des bruitages, pour oreilles.py synchro
write_wav(f"{OUTDIR}/sfx.wav", build_sfx_track(sfx, TOTAL, journal=JOURNAL))
# ---------------- musique : des extraits d'un titre, posés après la mise à niveau de la voix
_titres = {}


def _titre(fichier, sr=48000):
    """le titre entier, décodé une fois (sans recherche dans le fichier : un mp3 ne se cale pas toujours à l'échantillon près)"""
    if fichier not in _titres:
        brut = subprocess.run(["ffmpeg", "-v", "error", "-i", fichier, "-ac", "2", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True, check=True).stdout
        _titres[fichier] = np.frombuffer(brut, np.int16).reshape(-1, 2)
    return _titres[fichier]


def _sonie(x, sr=48000):
    """sonie intégrée (LUFS) d'un passage, mesurée par ffmpeg (ebur128)"""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-", "-af", "ebur128", "-f", "null", "-"],
                       input=np.ascontiguousarray(x, np.float32).tobytes(), capture_output=True).stderr.decode("utf-8", "replace")
    m = re.findall(r"I:\s+(-?[0-9.]+) LUFS", r)
    return float(m[-1]) if m else None


def piste_musique(extraits, total, journal, sr=48000):
    out = np.zeros((int(total * sr) + sr, 2), np.float32)
    for e in extraits:
        x = _titre(e["fichier"], sr); i0, i1 = int(round(e["debut"] * sr)), int(round(e["fin"] * sr))
        ext = x[i0:i1].astype(np.float32) / 32768.0
        if "gain" in e: g = float(e["gain"]); note = "gain imposé"
        else:
            a, b = e.get("mesure", (e["debut"], e["fin"]))
            L = _sonie(x[int(round(a * sr)):int(round(b * sr))].astype(np.float32) / 32768.0, sr)
            g = 10 ** ((e.get("lufs", -14.0) - L) / 20) if L is not None else 1.0; note = f"{L} LUFS mesurés de {a} à {b} s"
        if e.get("db"): g *= 10 ** (float(e["db"]) / 20); note += f", {float(e['db']):+.1f} dB"       # en retrait sous une voix, par exemple
        ki, ko = int(e.get("fondu_in", 0.02) * sr), int(e.get("fondu_out", 0.3) * sr)
        if ki: ext[:ki] *= np.linspace(0, 1, ki, dtype=np.float32)[:, None]
        if ko: ext[-ko:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, ko, dtype=np.float32)))[:, None]
        ancre = float(e.get("ancre", 0.0)); p0 = int(round((e["t"] - ancre) * sr))
        a0, p0 = max(0, -p0), max(0, p0); n = max(0, min(len(ext) - a0, len(out) - p0))
        out[p0:p0 + n] += ext[a0:a0 + n] * g
        print(f"musique : {os.path.basename(e['fichier'])} de {e['debut']} à {e['fin']} s, posée à {e['t'] - ancre:.3f} s du montage, gain {20 * np.log10(g):+.1f} dB ({note})", flush=True)
        journal.append({"t": round(float(e["t"]), 4), "role": "musique", "fichier": os.path.basename(e["fichier"]), "dossier": os.path.dirname(os.path.abspath(e["fichier"])),
                        "ancre": round(ancre, 4), "debut": e["debut"], "fin": e["fin"], "gain": round(float(g), 4)})
    return (np.clip(out, -1, 1) * 32767).astype(np.int16)


MUSIQUE = P.get("musique") or []
if MUSIQUE: write_wav(f"{OUTDIR}/musique.wav", piste_musique(MUSIQUE, TOTAL, JOURNAL))
write_journal(f"{OUTDIR}/bruitages.json", JOURNAL, "build_serie.py")
BAR_END = P.get("bar_end", MAIN)
bar = Image.new("RGBA", (W, 7), C.rgb(P.get("bar_color", C.COULEUR_2)) + (240,)); bar.save(f"{OUTDIR}/bar.png")
REPL = [(t0, p) for t0, p in P.get("replace", [])]            # segments opaques posés sur le montage
if FINP: REPL.append((FINP["t0"], FIN_MP4))
json.dump({"behind": [(b["t0"], b["t1"], b["texte"], b["out"]) for b in BEHIND], "replace": REPL, "main": MAIN, "total": TOTAL, "bar_end": BAR_END},
          open(f"{OUTDIR}/events.json", "w"), indent=1)
print("overlay.ass écrit,", len(a.ev), "événements ; durée", round(TOTAL, 2))
if stage == "ass": sys.exit(0)

# ---------------- assemblage ffmpeg
inputs = ["-i", SRC]; fc = [f"[0:v]trim=0:{MAIN},setpts=PTS-STARTPTS,format=yuv420p[v0]"]; cur = "v0"; idx = 1
for k, (t0, t1, path) in enumerate([(b["t0"], b["t1"], b["out"]) for b in BEHIND] + [(t0, TOTAL + 1, p) for t0, p in REPL]):
    inputs += ["-i", path]
    fc.append(f"[{idx}:v]setpts=PTS+{t0}/TB[o{k}]")
    fc.append(f"[{cur}][o{k}]overlay=0:0:enable='between(t,{t0},{t1 - 0.02})':eof_action=pass[w{k}]"); cur = f"w{k}"; idx += 1
if P.get("progress_bar"):
    inputs += ["-loop", "1", "-framerate", str(FPS), "-i", f"{OUTDIR}/bar.png"]
    fc.append(f"[{idx}:v]format=rgba[bar]"); idx += 1
    fc.append(f"[{cur}][bar]overlay=x='-W+W*t/{BAR_END:.3f}':y=0:enable='lt(t,{BAR_END:.3f})':eof_action=pass:shortest=0[vb]"); cur = "vb"
fc.append(f"[{cur}]ass={ASS}:fontsdir={C.FONTS}[vout]")
inputs += ["-i", f"{OUTDIR}/sfx.wav"]
fc.append(f"[0:a]atrim=0:{MAIN},asetpts=PTS-STARTPTS,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a0]")
pistes = f"[a0][{idx}:a]"; idx += 1
if MUSIQUE:
    inputs += ["-i", f"{OUTDIR}/musique.wav"]; pistes += f"[{idx}:a]"; idx += 1
fc.append(f"{pistes}amix=inputs={pistes.count('[')}:normalize=0:duration=first,alimiter=limit=0.94:level=false[aout]")
tmp = f"{OUTDIR}/render.mp4"; OUT = f"{WD}/{P.get('output', 'montage')}.mp4"
cmd = ["ffmpeg", "-y", "-v", "error", "-stats"] + inputs + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
       "-c:v", "libx264", "-preset", "fast", "-crf", str(P.get("crf", 18)), "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
       "-c:a", "aac", "-b:a", "256k", "-aac_pns", "0", "-aac_is", "0", "-ar", "48000", "-flags:a", "+bitexact", "-movflags", "+faststart", "-map_metadata", "-1", "-t", f"{TOTAL:.3f}", tmp]
subprocess.run(cmd, check=True)
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-c", "copy", "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1", "-map_metadata:s:v", "-1",
                "-map_metadata:s:a", "-1", "-fflags", "+bitexact", "-flags", "+bitexact", "-movflags", "+faststart", OUT], check=True)
os.remove(tmp)
write_journal(os.path.splitext(OUT)[0] + ".bruitages.json", JOURNAL, "build_serie.py")
print("fini ->", OUT)
