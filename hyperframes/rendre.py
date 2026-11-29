"""Rend l'ouverture ou la signature en vagues de la série avec HyperFrames.

Par défaut, un calque transparent (MOV ProRes 4444) à poser sur le montage avec poser.py.
Avec --apercu, un MP4 sur un fond d'essai, pour juger une proposition avant le montage.

Usage :
  python3 rendre.py fin --sport foot [-o fin.mov]
  python3 rendre.py ouverture --club "Nom du club" --sport foot [--info "SAMEDI À 15 H"] [-o ouverture.mov]
  python3 rendre.py fin --sport tennis --apercu -o apercu_fin.mp4

Ballons : foot, tennis, ou aucun (pas de ballon). Un autre se peint dans projet/assets/js/balles.js.
Préalable : bash preparer.sh (une fois par session)."""
import argparse
import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.join(ICI, "projet")
HF = os.path.join(ICI, "node_modules", ".bin", "hyperframes")
SPORTS = ["foot", "tennis", "aucun"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("quoi", choices=["fin", "ouverture"])
    p.add_argument("--sport", choices=SPORTS, default="foot")
    p.add_argument("--club", help="nom du club pour l'ouverture, tel qu'il doit s'afficher (mis en capitales)")
    p.add_argument("--info", help="ouverture : ligne facultative sous les vagues, en capitales (la date du match annoncé, par exemple)")
    p.add_argument("--apercu", action="store_true", help="MP4 sur fond d'essai au lieu du calque transparent")
    p.add_argument("-o", "--sortie")
    a = p.parse_args()
    if not os.path.exists(HF):
        sys.exit("HyperFrames n'est pas prêt : lancer d'abord bash " + os.path.join(ICI, "preparer.sh"))
    if a.quoi == "ouverture" and not a.club:
        sys.exit("--club est obligatoire pour l'ouverture")
    variables = {"sport": a.sport, "fond": "apercu" if a.apercu else "transparent"}
    if a.club:
        variables["club"] = a.club
    if a.info:
        variables["info"] = a.info
    sortie = os.path.abspath(a.sortie or ("%s%s.%s" % ("apercu_" if a.apercu else "", a.quoi, "mp4" if a.apercu else "mov")))
    cmd = [HF, "render", "-c", a.quoi + ".html", "--variables", json.dumps(variables, ensure_ascii=False),
           "-o", sortie, "--workers", "2", "--strict-variables"]
    cmd += ["--crf", "18"] if a.apercu else ["--format", "mov"]
    env = dict(os.environ)
    if not env.get("PUPPETEER_EXECUTABLE_PATH"):
        for c in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
            if os.path.exists(c):
                env["PUPPETEER_EXECUTABLE_PATH"] = c
                break
    r = subprocess.run(cmd, cwd=PROJET, env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(sortie):
        sys.stderr.write(r.stdout[-3000:] + r.stderr[-3000:])
        sys.exit("rendu HyperFrames en échec")
    print("%s (%s) -> %s" % (a.quoi, a.sport, sortie))


if __name__ == "__main__":
    main()
