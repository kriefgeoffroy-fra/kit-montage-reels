"""Sous-titres : applique les corrections du plan sur words.json, découpe en cartes.
Fonctions utilisées par build.py ; en ligne de commande : python3 captions.py plan.py (écrit caption_text.txt pour relecture)."""
import json, sys, os


def distribute(text, t0, t1):
    toks = text.split()
    n = sum(len(t) for t in toks) + len(toks) - 1
    out, cur = [], t0
    for t in toks:
        d = (t1 - t0) * (len(t) + 1) / (n + 1)
        out.append({"w": t, "s": round(cur, 3), "e": round(min(t1, cur + d), 3)}); cur += d
    return out


def apply(words, corrections, nocap=()):
    """corrections : liste de tuples
       ("replace", t0, t1, "texte")  remplace les mots qui commencent dans [t0, t1) (texte vide = supprime)
       ("insert", t0, t1, "texte")   insère du texte réparti entre t0 et t1 (mots manquants)
       ("sub", t0, t1, "ancien", "nouveau")  remplace un mot précis dans [t0, t1)"""
    W = [dict(w) for w in words]
    for c in corrections:
        kind = c[0]
        if kind == "replace":
            _, t0, t1, text = c
            idx = [i for i, w in enumerate(W) if t0 <= w["s"] < t1]
            if idx:
                a, b = W[idx[0]]["s"], W[idx[-1]]["e"]
                W = W[:idx[0]] + (distribute(text, a, b) if text else []) + W[idx[-1] + 1:]
        elif kind == "insert":
            _, t0, t1, text = c
            i = next((k for k, w in enumerate(W) if w["s"] >= t0), len(W))
            W = W[:i] + distribute(text, t0, t1) + W[i:]
        elif kind == "sub":
            _, t0, t1, old, new = c
            for w in W:
                if t0 <= w["s"] < t1 and w["w"].rstrip(".,!?") == old:
                    w["w"] = w["w"].replace(old, new)
    W = [w for w in W if w["w"].strip() and not any(a <= w["s"] < b for a, b in nocap)]
    for i, w in enumerate(W):
        nxt = W[i + 1]["s"] if i + 1 < len(W) else w["s"] + 0.5
        w["e"] = max(w["s"] + 0.08, min(w["e"], nxt))
    return W


def cards(words, max_words=4, max_chars=24, max_gap=0.7):
    out, cur = [], []
    for w in words:
        if cur:
            prev = cur[-1]
            chars = sum(len(x["w"]) for x in cur) + len(cur) + len(w["w"])
            if (len(cur) >= max_words or chars > max_chars or prev["w"][-1] in ".!?"
                    or (prev["w"][-1] == "," and len(cur) >= 2) or w["s"] - prev["e"] > max_gap):
                out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    return out


if __name__ == "__main__":
    import importlib.util
    spec = importlib.util.spec_from_file_location("plan", sys.argv[1]); plan = importlib.util.module_from_spec(spec); spec.loader.exec_module(plan)
    P = plan.PLAN; WD = os.path.dirname(os.path.abspath(sys.argv[1]))
    W = apply(json.load(open(f"{WD}/words.json")), P.get("corrections", []), P.get("nocap", []))
    open(f"{WD}/caption_text.txt", "w").write(" ".join(w["w"] for w in W))
    print(len(W), "mots,", len(cards(W)), "cartes -> caption_text.txt (à relire avant le rendu)")
