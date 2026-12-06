"""Rushs d'un épisode. Un rush se désigne par l'heure de son nom de fichier : 120000 pour 20260101_120000.mp4 (nommage du téléphone).
Un rush de plus de 400 Mo arrive découpé en morceaux (sous-dossier morceaux, nom.part00.mp4, nom.part01.mp4...) : il est relu
sans être recollé, avec le protocole concat de ffmpeg.
Deux dossiers, réglables par variable d'environnement :
  RUSHS    où sont les rushs (par défaut le sous-dossier rushs du dossier courant) ;
  TRAVAIL  où les outils rangent ce qu'ils en tirent (par défaut le dossier courant) : c<id>/ (son, pauses, images clés),
           pieces/ (morceaux d'image déjà convertis, réutilisés d'un rendu à l'autre), look/ (planches).
Usage : python3 rushs.py   (liste les rushs trouvés, avec leur durée et leur poids)"""
import glob, os, re, json, subprocess

RUSHS = os.environ.get("RUSHS", os.path.join(os.getcwd(), "rushs"))
TRAVAIL = os.environ.get("TRAVAIL", os.getcwd())
EXT = ("mp4", "MP4", "mov", "MOV")
_NOM = re.compile(r"^(\d{8})_(\d{6})(?:\.part\d+)?\.(?:mp4|mov)$", re.I)


def src(n):
    """chemin à donner à ffmpeg pour le rush n (fichier entier, ou suite de morceaux)"""
    for e in EXT:
        p = sorted(glob.glob(f"{RUSHS}/*_{n}.{e}")) + sorted(glob.glob(f"{RUSHS}/{n}.{e}"))
        if p: return p[0]
    parts = sorted(p for e in EXT for p in glob.glob(f"{RUSHS}/morceaux/*_{n}.part*.{e}"))
    assert parts, f"rush introuvable : {n} (ni {RUSHS}/*_{n}.mp4 ni morceaux)"
    return "concat:" + "|".join(parts)


def dossier(n):
    """dossier de travail du rush n (son 16 et 48 kHz, pauses, images clés)"""
    return f"{TRAVAIL}/c{n}"


def liste():
    """identifiants des rushs du téléphone présents dans RUSHS, entiers ou en morceaux, dans l'ordre du tournage"""
    ids = set()
    for p in glob.glob(f"{RUSHS}/*") + glob.glob(f"{RUSHS}/morceaux/*"):
        m = _NOM.match(os.path.basename(p))
        if m: ids.add(m.group(2))
    return sorted(ids)


if __name__ == "__main__":
    for n in liste():
        r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json", src(n)],
                                      capture_output=True, text=True).stdout or "{}").get("format", {})
        print(n, f"{float(r.get('duration', 0)):.2f} s", f"{int(r.get('size', 0)) / 1e6:.0f} Mo", "(morceaux)" if src(n).startswith("concat:") else "")
