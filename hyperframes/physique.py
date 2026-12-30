"""La pluie de ballons du kit : des ballons tombent du haut de l'image, se cognent, rebondissent sur un chiffre écrit en grand
et s'entassent en bas ; puis le sol s'ouvre et tout s'en va. Un ballon par licencié, par match, par but : le chiffre se voit
au lieu de se lire. Un type d'effets.py : {"type": "ballons", "t": 12.0, "nombre": 120, "sport": "foot", "libelle": "LICENCIÉS"}.

La chute est une vraie simulation (moteur Rapier, celui de React Three Rapier, sans React), faite une fois avant le rendu par
physique.mjs ; projet/ballons.html la dessine image par image, avec les ballons de balles.js. Même plan, même graine : même
chute, au bit près. Les impacts calculés donnent aussi le son : chaque rebond s'entend à l'instant et du côté où il se voit.
Réglages et règles : LISEZ-MOI.md, « La pluie de ballons »."""
import hashlib
import json
import math
import os
import subprocess
import sys
import wave

import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
PROJET = os.path.join(ICI, "projet")
POLICES = os.path.join(PROJET, "assets", "fonts")
W, H, FPS, SR = 1080, 1920, 30, 48000
# rebond : part de la vitesse rendue ; son : bruitage du kit et sa hauteur (1 : tel quel, 0,7 : plus grave)
# un autre ballon : une ligne ici, sa texture dans projet/assets/js/balles.js
SPORTS = {"foot": (0.60, "toc", 0.86), "tennis": (0.66, "toc", 1.3), "ping": (0.74, "ping", 1.0)}
MAXI = 1200                 # au-delà, les ballons ne sont plus que des points
PROFONDEUR = 5.4            # épaisseur du tas, en rayons
EPAISSEUR = 2.4             # épaisseur du chiffre, en rayons : devant ; derrière lui, un rang de ballons passe toujours (sans ça, ils
                            # s'arc-boutent entre le chiffre et le bord de l'image et plus rien ne tombe)


def rayon_auto(n, haut_tas):
    """Le rayon (px) qui donne un tas d'environ haut_tas pixels, sur toute la largeur (billes en vrac : 60 % de plein)."""
    return max(16.0, min(130.0, math.sqrt(haut_tas * 0.60 * W * PROFONDEUR / (max(1, n) * 4.18879))))


def mise_en_place(texte, libelle, e, poppins):
    """Taille et place du chiffre et de son étiquette, et les rectangles pleins que les ballons touchent."""
    from PIL import Image, ImageDraw, ImageFont
    x, y, largeur = float(e.get("x", 540)), float(e.get("y", 760)), float(e.get("largeur", 780))
    mise, masque = {}, Image.new("L", (W, H), 0)
    trait = ImageDraw.Draw(masque)
    bas = y
    if texte:
        fichier = os.path.join(POLICES, "Anton-Regular.ttf" if poppins else "InterDisplay-Black.otf")
        taille = int(e.get("taille", 430))
        while ImageFont.truetype(fichier, taille).getlength(texte) > largeur and taille > 80:
            taille -= 4
        f = ImageFont.truetype(fichier, taille)
        _, haut, _, dessous = f.getbbox(texte, anchor="ls")
        base = y - (haut + dessous) / 2.0
        trait.text((x - f.getlength(texte) / 2.0, base), texte, font=f, fill=255, anchor="ls",
                   stroke_width=int(max(10, taille * 0.055) / 2), stroke_fill=255)
        bas = base + dessous
        mise.update({"taille": taille, "x": x, "base": round(base, 2), "milieu": y})
    if libelle:
        tl = int(e.get("taille_libelle", max(40, min(66, (mise.get("taille") or 330) * 0.155))))
        f = ImageFont.truetype(os.path.join(POLICES, "Poppins-Bold.ttf" if poppins else "Inter-Bold.otf"), tl)

        def long(t):
            return f.getlength(t) + 2 * len(t) + 1.5 * tl
        lignes, mots = [libelle], libelle.split()
        if long(libelle) > 820 and len(mots) > 1:             # trop long pour une ligne : deux
            lignes = min(([" ".join(mots[:k]), " ".join(mots[k:])] for k in range(1, len(mots))), key=lambda c: max(map(long, c)))
        w, h = max(map(long, lignes)), (0.40 + 1.22 * len(lignes)) * tl
        haut = bas + (0.5 * tl if texte else -h / 2)
        mise["etiquette"] = {"x": round(x - w / 2, 1), "y": round(haut, 1), "w": round(w, 1), "h": round(h, 1), "taille": tl, "lignes": lignes}
        trait.rectangle([x - w / 2, haut, x + w / 2, haut + h], fill=255)
    m = np.asarray(masque) > 100
    if not m.any():
        return mise, []
    c = 12                                                    # une case de 12 px suffit : un ballon en fait au moins 32
    cases = m[:H // c * c, :W // c * c].reshape(H // c, c, W // c, c).any(axis=(1, 3))
    bandes, finies = {}, []
    for r in range(cases.shape[0] + 1):
        ligne = {}
        if r < cases.shape[0]:
            k = 0
            while k < cases.shape[1]:
                if cases[r, k]:
                    d = k
                    while k < cases.shape[1] and cases[r, k]:
                        k += 1
                    ligne[(d, k)] = bandes.pop((d, k), r)     # la même bande qu'à la ligne d'avant s'allonge
                k += 1
        finies += [[d * c, r0 * c, k * c, r * c] for (d, k), r0 in bandes.items()]
        bandes = ligne
    return mise, finies


def son_de_la_pluie(impacts, sport, duree, sons_dir, sortie):
    """Un son par rebond, plus fort quand le choc est plus fort, placé à gauche ou à droite comme à l'image. Le fichier commence
    au premier rebond qui s'entend ; renvoie cet instant."""
    _, role, hauteur = SPORTS[sport]
    cat = [s for s in json.load(open(os.path.join(sons_dir, "sons.json"), encoding="utf-8"))["sons"] if s["role"] == role]
    if not cat or not impacts:
        return None
    s = cat[0]
    brut = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(sons_dir, s["fichier"]), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                          capture_output=True, check=True).stdout
    x = np.frombuffer(brut, np.float32) * s.get("gain", 1.0)
    x = x[int(max(0.0, s.get("attaque", 0.0) - 0.004) * SR):]
    fmax = max(i[2] for i in impacts)
    gardes = sorted(sorted(impacts, key=lambda i: -i[2])[:320])
    t0 = max(0.0, gardes[0][0] - 0.01)
    alea, out = np.random.default_rng(1234567), np.zeros((int((duree - t0 + 0.6) * SR), 2), np.float32)
    for t, px, force in gardes:
        t -= t0
        p = hauteur * (0.86 + 0.3 * alea.random())
        y = np.interp(np.arange(0, len(x) - 1, p), np.arange(len(x)), x).astype(np.float32)
        a = (force / fmax) ** 1.5
        g = 0.5 + 0.38 * (px / W - 0.5)                      # largeur stéréo modérée
        i0 = int(round(t * SR))
        n = min(len(y), len(out) - i0)
        if n > 0:
            out[i0:i0 + n, 0] += y[:n] * a * math.cos(g * math.pi / 2) * 1.414
            out[i0:i0 + n, 1] += y[:n] * a * math.sin(g * math.pi / 2) * 1.414
    out *= 0.30 / max(1e-6, float(np.sqrt((out ** 2).sum(axis=1).max() / 2)))
    out = np.tanh(out * 1.6) / 1.6
    with wave.open(sortie, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())
    return t0


def calculer(scenario, cache):
    """Lance physique.mjs, ou reprend une chute déjà calculée avec le même scénario ; renvoie sa clé, ses fichiers, son bilan."""
    calcul = open(os.path.join(ICI, "physique.mjs"), encoding="utf-8").read()
    cle = hashlib.sha1((json.dumps(scenario, sort_keys=True) + calcul).encode()).hexdigest()[:16]
    f_sc, f_js, f_im, f_bilan = (os.path.join(cache, "chute-%s%s" % (cle, x)) for x in (".json", ".js", "-impacts.json", "-bilan.json"))
    if not (os.path.exists(f_js) and os.path.exists(f_bilan)):
        with open(f_sc, "w", encoding="utf-8") as f:
            json.dump(scenario, f)
        r = subprocess.run(["node", os.path.join(ICI, "physique.mjs"), f_sc, f_js, f_im], cwd=ICI, capture_output=True, text=True)
        if r.returncode:
            sys.exit("la chute ne se calcule pas (bash preparer.sh a-t-il tourné ?) : " + r.stderr[-600:])
        with open(f_bilan, "w") as f:
            f.write(r.stdout)
    return cle, f_js, f_im, json.load(open(f_bilan))


def preparer(e, T, variables, rendre, dos, copier_asset, sons_dir, cache):
    """Calcule la chute, rend le calque, fabrique le son. Renvoie les bruitages (même forme que dans effets.py)."""
    sport = e.get("sport", "foot")
    if sport not in SPORTS:
        sys.exit("ballons : sport inconnu (%s) ; au choix : %s" % (sport, ", ".join(SPORTS)))
    n = int(e.get("nombre", 0))
    if not 1 <= n <= MAXI:
        sys.exit("ballons : il faut un nombre de ballons (nombre), de 1 à %d" % MAXI)
    texte = str(e.get("texte", n if e.get("chiffre", True) else ""))
    libelle = str(e.get("libelle", ""))
    chiffres = "".join(c for c in texte if c.isdigit())
    if chiffres and int(chiffres) != n:
        print("  attention : %s à l'image pour %d ballons. « Un ballon par personne » ne serait pas vrai : ne pas l'écrire." % (texte, n))
    d = e["duree"]
    ts = float(e.get("t_sortie", round(d - 0.85, 3)))
    tp = float(e.get("t_pluie", 0.35))
    dp = float(e.get("d_pluie", max(0.6, min(2.0, 0.5 + n / 200.0))))
    if ts >= 0 and tp + dp > ts - 0.6:
        sys.exit("ballons : la pluie (%.1f s) ne laisse pas voir le tas avant la sortie : allonger duree" % dp)
    mise, obstacles = mise_en_place(texte, libelle, e, variables.get("police") == "poppins")
    rayon = float(e.get("rayon", rayon_auto(n, float(e.get("haut_tas", 560)))))
    if libelle:                                               # texte de l'étiquette : blanc sur un accent foncé, encre sur un clair
        h = str(variables.get("c_accent", "#3EC6FF")).lstrip("#")
        r, v, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        mise["clair"] = 0.2126 * r ** 2.2 + 0.7152 * v ** 2.2 + 0.0722 * b ** 2.2 < 0.36
    scenario = {"nombre": n, "rayon": round(rayon, 3), "forme": "balle", "profondeur": round(rayon * PROFONDEUR, 2),
                "epaisseur": round(rayon * EPAISSEUR, 2), "largeur": W, "hauteur": H, "fps": FPS, "duree": round(d, 4), "t_pluie": tp, "d_pluie": dp, "t_sortie": ts,
                "gravite": float(e.get("gravite", 3600)), "rebond": float(e.get("rebond", SPORTS[sport][0])), "frottement": 0.3,
                "graine": int(e.get("graine", 1234567)), "sol": float(e.get("sol", H)), "obstacles": obstacles}
    os.makedirs(cache, exist_ok=True)
    for essai in range(9):                                    # tous en bas avant la sortie : sinon, des ballons un peu plus petits
        cle, f_js, f_im, b = calculer(scenario, cache)
        tous, coinces = b["laches"] == n and b["dedans"] == n, b["perches"] > max(2, 0.04 * n)
        if tous and not coinces:
            break
        if "rayon" in e or essai == 8 or rayon * 0.93 < 16:
            if tous:
                print("  attention : %d ballons restent au-dessus du chiffre. Baisser rayon ou largeur, ou allonger duree." % b["perches"])
                break
            sys.exit("ballons : %d lâchés et %d à l'image sur %d. Allonger duree ou d_pluie, ou baisser rayon." % (b["laches"], b["dedans"], n))
        rayon *= 0.93
        scenario.update({"rayon": round(rayon, 3), "profondeur": round(rayon * PROFONDEUR, 2), "epaisseur": round(rayon * EPAISSEUR, 2)})
    print("  ballons : %d (rayon %d px), tous à l'image ; %d rebonds" % (n, round(rayon), b["impacts"]))
    variables.update({"sport": sport, "texte": texte, "libelle": libelle, "mise": json.dumps(mise, ensure_ascii=False), "t_sortie": ts})
    if "voile" in e:
        variables["voile"] = e["voile"]
    e["_calque"] = rendre("ballons", variables, d, dos, {"<!--CHUTE-->": '<script src="%s"></script>' % copier_asset(f_js, "chute.js")})
    sons = [(T + 0.02, "whoosh", 0.22, 0, 0, None)] if texte else []
    f_son = os.path.join(cache, "pluie-%s-%s.wav" % (sport, cle))
    t0 = son_de_la_pluie(json.load(open(f_im)), sport, d, sons_dir, f_son)
    if t0 is not None:
        sons.append((T + t0, f_son, 1.0, 0, 0, None))
    if ts >= 0:
        sons.append((T + ts, "whoosh", 0.3, 0, 0, None))
    return sons
