"""Les effets en gros pixels du kit, façon jeu d'arcade. Deux types d'effets.py :

  {"type": "arcade", "t": 3.0, "duree": 8.0, "figures": [{"t": 0.8, "nom": "OLLIE", "points": 100, "x": 540, "y": 1300}, ...],
   "chute": {"t": 7.0, "x": 540, "y": 1350}}
      le nom de chaque figure, ses points qui filent vers le score, « x2 COMBO », « x3 COMBO », et la chute qui casse tout ;
  {"type": "pixels", "t": 12.0, "elements": [{"fx": "ui/confetti", "t": 0, "x": 540, "y": 1400}]}
      n'importe lequel des 244 effets de pixelFX (patch-gg/pixelfx, MIT), posé où l'on veut.

Usage : python3 pixels.py installer         récupère pixelFX au commit de pixelfx.json et l'assemble (preparer.sh le lance)
        python3 pixels.py liste [MOT]       les effets, leur durée, leur taille ; avec un mot, leurs options aussi
Réglages et règles : LISEZ-MOI.md, « Les gros pixels »."""
import json
import os
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.join(ICI, "projet")
BIB = os.path.join(PROJET, "assets", "lib", "pixelfx.js")
CATALOGUE = os.path.join(PROJET, "assets", "lib", "pixelfx.json")


# ------------------------------------------------------------------ la bibliothèque
def installer():
    """pixelFX au commit épinglé, vérifié, assemblé en un seul script que les pages chargent. Rien n'en est lancé ici, sauf
    la lecture de ses fiches (durée, taille) pour le catalogue."""
    p = json.load(open(os.path.join(ICI, "pixelfx.json"), encoding="utf-8"))
    entete = "/*! pixelfx %s, %s, commit %s, licence MIT" % (p["version"], p["depot"], p["commit"])
    if os.path.exists(BIB) and os.path.exists(CATALOGUE) and open(BIB, encoding="utf-8").readline().startswith(entete):
        return
    copie = os.path.join(os.path.expanduser(os.environ.get("PIXELFX_CACHE", "~/.cache/kit-pixelfx")), p["commit"][:12])

    def git(*a):
        return subprocess.run(["git", "-C", copie, *a], capture_output=True, text=True)
    if not os.path.isdir(os.path.join(copie, ".git")) or git("rev-parse", "HEAD").stdout.strip() != p["commit"]:
        shutil.rmtree(copie, ignore_errors=True)
        os.makedirs(copie)
        git("init", "-q")
        r = git("fetch", "-q", "--depth", "1", "https://github.com/" + p["depot"], p["commit"])
        if r.returncode:
            sys.exit("pixelFX ne se récupère pas : " + r.stderr.strip()[-300:])
        git("checkout", "-q", "FETCH_HEAD")
    if git("rev-parse", "HEAD").stdout.strip() != p["commit"] or git("status", "--porcelain").stdout.strip():
        sys.exit("la copie de pixelFX n'est pas celle de pixelfx.json : supprimer " + copie)
    os.makedirs(os.path.dirname(BIB), exist_ok=True)
    entree = copie + "-entree.mjs"
    open(entree, "w", encoding="utf-8").write(
        'import * as core from "%s/src/core/index.js";\nimport * as ui from "%s/src/fx/ui/_lib.js";\n'
        'import { effects as effets } from "%s/src/fx/index.js";\nglobalThis.PixelFX = { version: "%s", core, ui, effets };\n'
        % (copie, copie, copie, p["version"]))
    r = subprocess.run([os.path.join(ICI, "node_modules", ".bin", "esbuild"), entree, "--bundle", "--minify", "--format=iife",
                        "--charset=utf8", "--legal-comments=none", "--log-level=error", "--outfile=" + BIB + ".tmp"], capture_output=True, text=True)
    if r.returncode:
        sys.exit("pixelFX ne s'assemble pas : " + r.stderr[-400:])
    notice = " ".join(open(os.path.join(copie, "LICENSE"), encoding="utf-8").read().split("\n\n")[1].split())
    corps = open(BIB + ".tmp", encoding="utf-8").read()
    open(BIB, "w", encoding="utf-8").write("%s\n    %s\n    Une partie du code vient de Hugo Duprez (Sprite Fusion) et de Hollow Crown, sous licence MIT. */\n%s" % (entete, notice, corps))
    os.remove(BIB + ".tmp")
    lire = ('await import("%s"); const o = {}; for (const [k, m] of Object.entries(PixelFX.effets)) { const e = m.meta; '
            'o[k] = { duree: e.duration, boucle: !!e.loop, taille: e.size, origine: e.origin, personnage: !!e.actor, quoi: e.desc, options: e.options || {} }; } '
            'console.log(JSON.stringify(o));' % BIB)
    r = subprocess.run(["node", "--input-type=module", "-e", lire], capture_output=True, text=True)
    if r.returncode:
        sys.exit("le catalogue de pixelFX ne se lit pas : " + r.stderr[-400:])
    open(CATALOGUE, "w", encoding="utf-8").write(r.stdout)
    print("pixelFX %s prêt : %d effets" % (p["version"], len(json.loads(r.stdout))))


def catalogue():
    if not os.path.exists(CATALOGUE):
        sys.exit("pixelFX n'est pas prêt : lancer d'abord bash " + os.path.join(ICI, "preparer.sh"))
    return json.load(open(CATALOGUE, encoding="utf-8"))


# ------------------------------------------------------------------ les plans
def arcade(e):
    """Les éléments et les sons d'une partie : figures, combo, score, chute. Les instants sont ceux du calque."""
    d, figs = e["duree"], sorted(e.get("figures", []), key=lambda f: f["t"])
    if not figs:
        sys.exit("arcade : il faut au moins une figure (figures : t, nom, points, x, y)")
    sc = dict({"x": 60, "y": 236, "titre": "SCORE"}, **(e.get("score") or {}))
    perdu, acc = e.get("chute"), e.get("couleurs", {})
    xm, ym = e.get("x", 540), e.get("y", 640)
    roles = dict({"points": "points", "combo": "combo", "perdu": "perdu"}, **(e.get("sons") or {}))
    fond, devant, sons, gains, suite = [], [], [], [], 0
    fins = [f["t"] for f in figs[1:]] + [perdu["t"] if perdu else d - 0.3]
    for f, fin in zip(figs, fins):
        t, pts, suite = f["t"], f.get("points", 0), suite + 1
        place = max(0.7, min(1.75, fin - t - 0.08))
        x, y = f.get("x", 540), f.get("y", 1300)
        if f.get("glisse"):                   # une glissade (barre, muret) : des étincelles tant qu'elle dure
            fond.append({"type": "etincelles", "t": t, "duree": f["glisse"], "x": x, "y": y, "sens": f.get("sens", -1), "sol": f.get("sol"), "couleur": acc.get("etincelles")})
        elif f.get("impact", True):
            fond.append({"fx": "impacts/heavy-landing", "t": t, "x": x, "y": y, "palette": acc.get("poussiere", ["#23262c", "#3a3f48", "#5a606b", "#838a96", "#aeb4be", "#d3d7de", "#f2f4f7"]),
                         "options": {"stone": "#5a606b"}, "graine": 14 + suite})
        if f.get("nom"):
            devant.append({"type": "mot", "texte": f["nom"], "t": t, "duree": place, "x": xm, "y": ym, "couleur": f.get("couleur") or acc.get("nom", "#FFFFFF")})
        if pts:
            arrivee = t + 0.55 + 0.34
            # les points montent de 100 px au-dessus de la figure ; s'ils devaient passer sur le combo, ils se mettent dessous
            yp = f.get("y_points", y - 150 if y - 250 > ym + 285 or y < ym - 200 else y + 215)
            devant.append({"type": "points", "valeur": "+%d" % pts, "t": t + 0.03, "x": f.get("x_points", x), "y": yp, "vers": [sc["x"] + 190, sc["y"] + 96],
                           "couleur": acc.get("points")})
            gains.append([round(arrivee, 3), pts])
            sons.append((t + 0.03, roles["points"], 0.9, None, 0, None))
        if suite > 1 and e.get("combo", True):
            # l'effet dure 1,45 s : quand la figure suivante arrive avant, il va un peu plus vite au lieu de la chevaucher
            devant.append({"fx": "ui/combo-counter", "t": t + 0.26, "vitesse": round(min(1.7, max(1.0, 1.45 / max(0.5, fin - t - 0.28))), 3), "x": xm, "y": ym + 190, "palette": acc.get("combo"), "options": {"count": suite, "label": e.get("mot_combo", "COMBO")}})
            sons.append((t + 0.36, roles["combo"], 0.8, None, 0, None))
    if perdu:
        t = perdu["t"]
        fond.append({"fx": "impacts/ground-slam", "t": t, "x": perdu.get("x", 540), "y": perdu.get("y", 1350), "palette": acc.get("chute"), "options": {"stone": "#5a606b"}})
        if perdu.get("mot", "COMBO|PERDU"):
            devant.append({"type": "mot", "texte": perdu.get("mot", "COMBO|PERDU"), "t": t + 0.12, "duree": max(0.8, min(1.6, d - t - 0.7)), "x": xm, "y": ym,
                           "couleur": acc.get("perdu", "#E63946"), "secousse": True, "sortie": "chute"})
        sons += [(t, "boom", 0.3, None, 0, None), (t + 0.16, roles["perdu"], 0.9, None, 0, None)]
    if e.get("score", True) is not False:
        devant.append({"type": "score", "t": 0, "duree": d, "x": sc["x"], "y": sc["y"], "titre": sc["titre"], "gains": gains, "depart": sc.get("depart", 0),
                       "chiffres": sc.get("chiffres", 5), "couleur": acc.get("points"), "couleur_titre": acc.get("score", "#FFFFFF"), "t_perdu": perdu["t"] if perdu else None})
    return [{k: v for k, v in x.items() if v is not None} for x in fond + devant], sons


def preparer(e, T, variables, rendre, dos):
    """Rend le calque ; renvoie les bruitages (même forme que dans effets.py)."""
    cat = catalogue()
    if e["type"] == "arcade":
        if e.get("duree") is None:
            tout = [f["t"] + 1.9 for f in e.get("figures", [])] + ([e["chute"]["t"] + 2.3] if e.get("chute") else [])
            e["duree"] = round(max(tout or [3.0]), 3)
        e["couleurs"] = dict({"combo": variables.get("c_accent", "#3EC6FF")}, **(e.get("couleurs") or {}))   # sans consigne, l'accent du plan
        elements, sons = arcade(e)
    else:
        elements = e.get("elements") or ([{"fx": e["fx"], "x": e.get("x", 540), "y": e.get("y", 960), "palette": e.get("palette"), "options": e.get("options", {})}] if e.get("fx") else [])
        if not elements:
            sys.exit("pixels : il faut ce qui se dessine (elements, ou fx, x et y)")
        elements = [{k: v for k, v in dict({"t": 0}, **x).items() if v is not None} for x in elements]
        sons = [(x["t"], x["son"], x.get("gain", 0.4), None, 0, None) for x in elements if x.get("son")]
        if e.get("duree") is None:
            e["duree"] = round(max(x["t"] + (x.get("duree") or cat.get(x.get("fx"), {}).get("duree") or 1.6) for x in elements) + 0.05, 3)
    for x in elements:
        if x.get("type", "fx") != "fx":
            continue
        if x["fx"] not in cat:
            proches = [k for k in cat if x["fx"].split("/")[-1].split("-")[0] in k]
            sys.exit("effet pixelFX inconnu : %s%s. Tous : python3 pixels.py liste" % (x["fx"], " (peut-être %s)" % ", ".join(proches[:5]) if proches else ""))
        if cat[x["fx"]]["personnage"] and e["type"] == "pixels":
            print("  attention : %s se dessine autour d'un petit personnage gris de jeu, pas autour de la personne filmée" % x["fx"])
    variables.update({"elements": json.dumps(elements, ensure_ascii=False), "pixel": e.get("pixel", 4)})
    e["_calque"] = rendre("pixels", variables, e["duree"], dos)
    e["_fin"] = T + e["duree"]
    return [(T + t, r, g, a, b, c) for (t, r, g, a, b, c) in sons]


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["installer"]:
        installer()
    elif a[:1] == ["liste"]:
        for k, m in catalogue().items():
            if len(a) < 2 or a[1].lower() in (k + " " + m["quoi"]).lower():
                print("%-30s %5.2f s %-7s %3d x %-3d %s%s" % (k, m["duree"], "boucle" if m["boucle"] else "", m["taille"][0], m["taille"][1], "[personnage] " if m["personnage"] else "", m["quoi"]))
                if len(a) > 1:                                # une recherche : les options aussi, à mettre dans « options »
                    print("%32soptions : %s" % ("", ", ".join("%s %s" % (o, json.dumps(v, ensure_ascii=False)) for o, v in m.get("options", {}).items() if o != "palette") or "aucune"))
    else:
        sys.exit(__doc__)
