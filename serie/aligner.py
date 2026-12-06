"""Sous-titres : cale le texte relu de chaque segment (sous_titres.py du dossier de l'épisode, dictionnaire TEXTE) sur les mots
horodatés par Parakeet (words_raw.json, fait par transcrire.py), dans le temps du montage. Les mots reconnus gardent leur
horodatage ; les mots manquants sont répartis entre leurs voisins. Un mot peut porter une ancre « mot@42.5 » (temps du
rush source du segment) pour fixer son début.
Usage : python3 aligner.py DOSSIER_EPISODE   ->  words.json et caption_text.txt dans ce dossier"""
import json, re, unicodedata, difflib, sys, os
EP = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("EP", "ep")

TM = json.load(open(EP + "/timemap.json"))
RAW = json.load(open(EP + "/words_raw.json"))
SEG = {s["id"]: s for s in TM["segs"]}

import importlib.util
_spec = importlib.util.spec_from_file_location("sous_titres", f"{EP}/sous_titres.py")
_st = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_st)
TEXTE = _st.TEXTE
EQUIV = {"sept": "7", "7eme": "septieme"}


def norm(w):
    w = unicodedata.normalize("NFD", w.lower()); w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", w)


out, report = [], []
for sid, texte in TEXTE.items():
    s = SEG[sid]; a, b = s["out_a"], s["out_b"]
    hyp = [w for w in RAW if w.get("seg") == sid and norm(w["w"])]
    toks = []
    for t in texte.split():
        anchor = None
        if "@" in t:
            t, at = t.rsplit("@", 1); anchor = s["out_a"] + (float(at) - s["a"])
        if not norm(t) and toks:                             # ponctuation isolée : collée au mot précédent
            toks[-1]["w"] += " " + t; continue
        toks.append({"w": t, "s": anchor, "fixed": anchor is not None})
    key = lambda x: norm(x).rstrip("s") or norm(x)
    hn = [key(w["w"]) for w in hyp]; tn = [key(t["w"]) for t in toks]
    sm = difflib.SequenceMatcher(a=hn, b=tn, autojunk=False)
    matched = 0
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            t = toks[blk.b + k]
            if t["s"] is None:
                t["s"] = hyp[blk.a + k]["s"]; t["m"] = True; matched += 1
    # mots sans horodatage : répartis entre le voisin connu précédent et le suivant, au prorata des caractères
    i = 0
    while i < len(toks):
        if toks[i]["s"] is not None: i += 1; continue
        j = i
        while j < len(toks) and toks[j]["s"] is None: j += 1
        left = toks[i - 1]["s"] if i > 0 else a + 0.05
        right = toks[j]["s"] if j < len(toks) else b - 0.10
        grp = toks[i:j]
        if i > 0:
            n0 = len(toks[i - 1]["w"]) + 1; tot = n0 + sum(len(g["w"]) + 1 for g in grp); cur = left + (right - left) * n0 / tot
        else:
            tot = sum(len(g["w"]) + 1 for g in grp); cur = left
        for g in grp:
            g["s"] = round(cur, 3); cur += (right - left) * (len(g["w"]) + 1) / tot
        i = j
    # ordre strictement croissant et fins de mots
    for k in range(1, len(toks)):
        if toks[k]["s"] <= toks[k - 1]["s"]: toks[k]["s"] = round(toks[k - 1]["s"] + 0.06, 3)
    for k, t in enumerate(toks):
        nxt = toks[k + 1]["s"] if k + 1 < len(toks) else min(b - 0.02, t["s"] + 0.6)
        t["e"] = round(max(t["s"] + 0.08, min(nxt, t["s"] + 0.9)), 3)
        out.append({"w": t["w"], "s": round(t["s"], 3), "e": t["e"]})
    report.append(f"{sid:7s} {len(toks):3d} mots, {matched:3d} calés sur Parakeet, {sum(1 for t in toks if t.get('fixed')):2d} ancres | "
                  + " ".join(f"{t['w']}[{t['s']:.2f}]" for t in toks if not t.get("m")))
out.sort(key=lambda w: w["s"])
json.dump(out, open(EP + "/words.json", "w"), ensure_ascii=False)
open(EP + "/caption_text.txt", "w", encoding="utf-8").write(" ".join(w["w"] for w in out) + "\n")
print("\n".join(report)); print(len(out), "mots -> ep/words.json")
