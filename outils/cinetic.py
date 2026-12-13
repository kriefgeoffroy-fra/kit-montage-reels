"""cinetic : films de lancement, teasers et motion design écrits en code par l'agent, rendus avec Remotion.
Usage : python3 cinetic.py preparer [DOSSIER]
Récupère la version épinglée dans cinetic.json (DOSSIER : ~/cinetic par défaut), vérifie son commit, Node 22 ou plus,
ffmpeg 6 ou plus et un Chrome pour Remotion, puis dit où lire sa fiche (skills/cinetic/SKILL.md) et comment lancer un film.
Le skill de cinetic se suit tel quel ; ce script ne change rien à son contenu."""
import json, os, re, shutil, subprocess, sys

ICI = os.path.dirname(os.path.abspath(__file__))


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
    ok = True
    node = version(["node", "--version"], r"v(\d+)\.(\d+)")
    if not node or node < (22, 0):
        print(f"Node 22 ou plus exigé (trouvé : {node and '.'.join(map(str, node))})")
        ok = False
    ff = version(["ffmpeg", "-version"], r"ffmpeg version n?(\d+)\.(\d+)")
    if not ff or ff < (6, 0):
        print(f"ffmpeg 6 ou plus exigé (trouvé : {ff and '.'.join(map(str, ff))})")
        ok = False
    chrome = os.environ.get("CINETIC_BROWSER") or os.environ.get("REMOTION_CHROME") or next(
        (shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
    skill = os.path.join(dossier, "skills", "cinetic", "SKILL.md")
    print(f"cinetic {p['version']} (commit {p['commit'][:12]}) dans {dossier}")
    print(f"fiche à lire et à suivre : {skill}")
    print(f"nouveau film : node {dossier}/skills/cinetic/kit/scripts/new-film.mjs DOSSIER_DU_FILM --name \"Nom\"")
    if chrome:
        print(f"navigateur pour Remotion : export CINETIC_BROWSER={chrome}   (sinon Remotion télécharge le sien, souvent refusé)")
    else:
        print("aucun Chrome trouvé : Remotion essaiera de télécharger le sien (souvent refusé par un proxy)")
    print("à savoir : en moyenne 95 minutes et 626 000 tokens par film d'après l'évaluation de l'auteur, à réserver aux "
          "vidéos qui comptent ; Remotion est gratuit pour un particulier ou une structure de trois personnes au plus ; une "
          "entreprise plus grande a besoin d'une licence, et un organisme public n'a droit à la licence gratuite qu'avec un "
          "accord écrit de Remotion (remotion.dev/license) ; les banques de sons, "
          "de musiques et d'images que cinetic appelle peuvent être refusées par un proxy : prendre alors les bruitages du kit")
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] != ["preparer"]:
        sys.exit(__doc__)
    sys.exit(0 if preparer(os.path.expanduser(a[1] if len(a) > 1 else "~/cinetic")) else 1)
