"""cinetic : films de lancement, teasers et motion design écrits en code par l'agent.
Usage : python3 cinetic.py preparer [DOSSIER]
Récupère la version épinglée dans cinetic.json (DOSSIER : ~/cinetic par défaut), vérifie son commit, Python 3.10 ou plus,
ffmpeg 6 ou plus et ffprobe, puis dit quelle fiche suivre : Studio (skills/cinetic-studio) pour un nouveau film, avec le moteur
de rendu de son choix, ou le kit Remotion de la version 2 (skills/cinetic) pour reprendre un film fait avec lui, qui demande
aussi Node 22 ou plus et un Chrome. Les skills de cinetic se suivent tels quels ; ce script ne change rien à leur contenu."""
import importlib.util, json, os, re, shutil, subprocess, sys

ICI = os.path.dirname(os.path.abspath(__file__))
# paquets Python des outils de Studio : module importé, nom à installer (chaque outil n'en demande qu'une partie)
PAQUETS = {"numpy": "numpy", "scipy": "scipy", "skia": "skia-python", "uharfbuzz": "uharfbuzz",
           "cv2": "opencv-python-headless"}


def version(cmd, motif):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True).stdout
    except FileNotFoundError:
        return None
    m = re.search(motif, out)
    return tuple(int(x) for x in m.groups()) if m else None


def preparer(dossier):
    p = json.load(open(os.path.join(ICI, "cinetic.json"), encoding="utf-8"))
    if not os.path.isdir(os.path.join(dossier, ".git")):
        r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", f"v{p['version']}",
                            f"https://github.com/{p['depot']}", dossier], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"cinetic ne se récupère pas : {r.stderr.strip()[-300:]}")
    tete = subprocess.run(["git", "-C", dossier, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if tete != p["commit"]:
        sys.exit(f"{dossier} est au commit {tete[:12]}, pas à celui de cinetic.json ({p['commit'][:12]}) : "
                 "le supprimer et relancer, ou changer cinetic.json après relecture de la nouvelle version")
    studio, kit = (os.path.join(dossier, "skills", s, "SKILL.md") for s in ("cinetic-studio", "cinetic"))
    ok = True
    if not os.path.isfile(studio):
        print(f"fiche de Studio introuvable : {studio}")
        ok = False
    if sys.version_info < (3, 10):
        print(f"Python 3.10 ou plus exigé (trouvé : {sys.version.split()[0]})")
        ok = False
    ff = version(["ffmpeg", "-version"], r"ffmpeg version n?(\d+)\.(\d+)")
    if not ff or ff < (6, 0):
        print(f"ffmpeg 6 ou plus exigé (trouvé : {ff and '.'.join(map(str, ff))})")
        ok = False
    if not shutil.which("ffprobe"):
        print("ffprobe introuvable (il vient avec ffmpeg)")
        ok = False
    print(f"cinetic {p['version']} (commit {p['commit'][:12]}) dans {dossier}")
    print(f"nouveau film, fiche à lire et à suivre : {studio}")
    print("   moteur de rendu au choix (HyperFrames, dans le kit, par exemple) ; Studio n'a pas besoin de Remotion")
    print("   sans consigne, Studio part en 1920 x 1080 à 60 images par seconde : donner le format vertical dès le départ")
    manque = [paquet for module, paquet in PAQUETS.items() if not importlib.util.find_spec(module)]
    print(f"   paquets Python de ses outils : {'pip install ' + ' '.join(manque) if manque else 'tous là'}")
    node = version(["node", "--version"], r"v(\d+)\.(\d+)")
    chrome = os.environ.get("CINETIC_BROWSER") or os.environ.get("REMOTION_CHROME") or next(
        (shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
    print(f"reprendre un film fait avec le kit Remotion de la version 2 : {kit}")
    if not node or node < (22, 0):
        print(f"   il demande Node 22 ou plus (trouvé : {node and '.'.join(map(str, node))})")
    if chrome:
        print(f"   navigateur pour Remotion : export CINETIC_BROWSER={chrome}   (sinon Remotion télécharge le sien, souvent refusé)")
    else:
        print("   aucun Chrome trouvé : Remotion essaiera de télécharger le sien (souvent refusé par un proxy)")
    print("à savoir : avec les premières versions, l'auteur mesurait en moyenne 95 minutes et 626 000 tokens par film, et il n'a "
          "rien publié pour la 3 : à réserver aux vidéos qui comptent ; Remotion (kit de la version 2 seulement) est gratuit pour "
          "un particulier ou une structure de trois personnes au plus ; une entreprise plus grande a besoin d'une licence, et un "
          "organisme public n'a droit à la licence gratuite qu'avec un accord écrit de Remotion (remotion.dev/license) ; le "
          "catalogue de musiques et de sons de Studio ne contient que des liens, chacun avec sa licence et souvent un crédit à "
          "mettre, et un proxy peut les refuser : prendre alors les bruitages du kit")
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] != ["preparer"]:
        sys.exit(__doc__)
    sys.exit(0 if preparer(os.path.expanduser(a[1] if len(a) > 1 else "~/cinetic")) else 1)
