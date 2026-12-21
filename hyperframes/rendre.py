"""Rend un calque de la série avec HyperFrames : l'ouverture ou la signature en vagues, un compteur ou un mot qui pope.

Par défaut, un calque transparent (MOV ProRes 4444) à poser sur le montage avec poser.py (ouverture, fin) ou
episode.py (compteur, pastille). Avec --apercu, un MP4 sur un fond d'essai, pour juger une proposition avant le montage.
Avec --images, un dossier d'images PNG transparentes (contrôle image par image).

Usage :
  python3 rendre.py fin --sport foot [-o fin.mov]
  python3 rendre.py ouverture --club "Nom du club" --sport foot [--info "SAMEDI À 15 H"] [-o ouverture.mov]
  python3 rendre.py fin --sport tennis --apercu -o apercu_fin.mp4
  python3 rendre.py fin --fermeture saut [-o fin.mov]                        (épisode dont le sport n'a pas de ballon)
  python3 rendre.py fin --fermeture ceinture [--couleur-ceinture "#17191f"] [-o fin.mov]   (sport de combat : une ceinture tombe)
  python3 rendre.py compteur --reglages compteur.json [-o compteur.mov]       (réglages : reglages.py compteur)
  python3 rendre.py pastille --reglages pastille.json [-o pastille.mov]       (réglages : reglages.py pastille)

Ballons : foot, tennis, ping (tennis de table), ou aucun (pas de ballon). Un autre se peint dans projet/assets/js/balles.js.
Fermeture de la signature (--fermeture) :
  rebond (par défaut) : avec un ballon, il rebondit sur la vague puis retombe sur la pastille de l'appel, qui saute, grossit
    et montre la suite de l'appel ; sans ballon (--sport aucun), la pastille sursaute seule et garde son texte : pour une
    vidéo hors série.
  saut : pour un épisode dont le sport n'a pas de ballon. Pas de ballon ; au même instant que le rebond, la pastille saute
    seule, grossit et montre la suite de l'appel. À poser avec poser.py --saut.
  ceinture : pour un sport de combat. Une ceinture nouée tombe du haut de l'image sur la pastille de
    l'appel, au même instant que le rebond, et ricoche ; la pastille réagit comme au rebond du ballon. Noire par défaut,
    --couleur-ceinture pour une autre (code de couleur à six chiffres). À poser avec poser.py --ceinture.
Le compteur et la pastille durent ce que disent leurs réglages (duree).
Préalable : bash preparer.sh (une fois par session)."""
import argparse
import json
import os
import re
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.join(ICI, "projet")
HF = os.path.join(ICI, "node_modules", ".bin", "hyperframes")
SPORTS = ["foot", "tennis", "ping", "aucun"]
FERMETURES = ["rebond", "saut", "ceinture"]  # façons de finir la signature sur l'appel à s'abonner ; une nouvelle s'ajoute ici et dans fin.html


def page_a_la_duree(quoi, duree):
    """Copie de la page avec la durée des réglages : HyperFrames lit la durée dans la page (data-duration)."""
    html = open(os.path.join(PROJET, quoi + ".html"), encoding="utf-8").read()
    html = re.sub(r'data-duration="[0-9.]+"', 'data-duration="%s"' % ("%.4f" % duree).rstrip("0").rstrip("."), html)
    nom = "rendu-%s-%d.html" % (quoi, os.getpid())
    open(os.path.join(PROJET, nom), "w", encoding="utf-8").write(html)
    return nom


def rendre(quoi, sortie, sport="foot", club=None, info=None, reglages=None, apercu=False, images=False, fermeture="rebond",
           couleur_ceinture=None):
    """Rend un calque et renvoie son chemin. reglages : dictionnaire (compteur, pastille). fermeture : celle de la signature (fin)."""
    if not os.path.exists(HF):
        sys.exit("HyperFrames n'est pas prêt : lancer d'abord bash " + os.path.join(ICI, "preparer.sh"))
    page, temporaire = quoi + ".html", None
    variables = {"fond": "apercu" if apercu else "transparent"}
    if quoi in ("fin", "ouverture"):
        variables["sport"] = sport
        if club:
            variables["club"] = club
        if info:
            variables["info"] = info
        if quoi == "fin":
            if fermeture not in FERMETURES:
                sys.exit("fermeture inconnue : %s (connues : %s)" % (fermeture, ", ".join(FERMETURES)))
            variables["fermeture"] = fermeture
            if fermeture in ("saut", "ceinture"):
                variables["sport"] = "aucun"          # le saut et la ceinture sont des fermetures sans ballon
            if fermeture == "ceinture" and couleur_ceinture:
                if not re.fullmatch(r"#[0-9a-fA-F]{6}", couleur_ceinture):
                    sys.exit("--couleur-ceinture : un code à six chiffres, par exemple #17191f")
                variables["ceinture"] = couleur_ceinture
    else:
        if not reglages:
            sys.exit("--reglages est obligatoire pour le %s (fichier de reglages.py %s)" % (quoi, quoi))
        variables["reglages"] = json.dumps(reglages, ensure_ascii=False)
        page = temporaire = page_a_la_duree(quoi, float(reglages["duree"]))
    sortie = os.path.abspath(sortie)
    cmd = [HF, "render", "-c", page, "--variables", json.dumps(variables, ensure_ascii=False),
           "-o", sortie, "--workers", "2", "--strict-variables"]
    if images:
        cmd += ["--format", "png-sequence"]
    else:
        cmd += ["--crf", "18"] if apercu else ["--format", "mov"]
    env = dict(os.environ)
    if not env.get("PUPPETEER_EXECUTABLE_PATH"):
        for c in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
            if os.path.exists(c):
                env["PUPPETEER_EXECUTABLE_PATH"] = c
                break
    try:
        r = subprocess.run(cmd, cwd=PROJET, env=env, capture_output=True, text=True)
    finally:
        if temporaire:
            os.remove(os.path.join(PROJET, temporaire))
    if r.returncode != 0 or not os.path.exists(sortie):
        sys.stderr.write(r.stdout[-3000:] + r.stderr[-3000:])
        sys.exit("rendu HyperFrames en échec")
    return sortie


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("quoi", choices=["fin", "ouverture", "compteur", "pastille"])
    p.add_argument("--sport", choices=SPORTS, default="foot")
    p.add_argument("--club", help="nom du club pour l'ouverture, tel qu'il doit s'afficher (mis en capitales)")
    p.add_argument("--info", help="ouverture : ligne facultative sous les vagues, en capitales (la date du match annoncé, par exemple)")
    p.add_argument("--fermeture", choices=FERMETURES, default="rebond", help="fin : la façon de finir sur l'appel à s'abonner")
    p.add_argument("--couleur-ceinture", help="fin, fermeture ceinture : couleur de la ceinture (noire par défaut), par exemple #7a4a21")
    p.add_argument("--reglages", help="compteur, pastille : fichier JSON de reglages.py (ou de remotion/outils)")
    p.add_argument("--apercu", action="store_true", help="MP4 sur fond d'essai au lieu du calque transparent")
    p.add_argument("--images", action="store_true", help="dossier d'images PNG transparentes au lieu du MOV")
    p.add_argument("-o", "--sortie")
    a = p.parse_args()
    if a.quoi == "ouverture" and not a.club:
        sys.exit("--club est obligatoire pour l'ouverture")
    reglages = json.load(open(a.reglages, encoding="utf-8")) if a.reglages else None
    ext = "" if a.images else ("mp4" if a.apercu else "mov")
    sortie = a.sortie or ("%s%s%s" % ("apercu_" if a.apercu else "", a.quoi, "." + ext if ext else ""))
    sortie = rendre(a.quoi, sortie, a.sport, a.club, a.info, reglages, a.apercu, a.images, a.fermeture, a.couleur_ceinture)
    detail = ""
    if a.quoi == "fin" and a.fermeture == "saut":
        detail = " (sans ballon, saut)"
    elif a.quoi == "fin" and a.fermeture == "ceinture":
        detail = " (ceinture)"
    elif a.quoi in ("fin", "ouverture"):
        detail = " (%s)" % a.sport
    print("%s%s -> %s" % (a.quoi, detail, sortie))


if __name__ == "__main__":
    main()
