#!/usr/bin/env python3
"""Client de l'API Openverse (sons et images sous licence libre) : recherche, téléchargement, fiche de crédit.

  python3 openverse.py chercher "whoosh" [--type audio|images] [--licence cc0] [--nombre 10] [--duree-max 3]
  python3 openverse.py commande sfx/commande.json dossier_de_sortie

L'API se passe de clé en accès anonyme : 20 résultats par page, 240 au plus, quelques requêtes par minute.
Un environnement qui ne joint pas api.openverse.org peut passer par l'action « Sons Openverse » : elle lance la commande
sur GitHub et dépose les candidats sur la branche depot-sons, que l'agent relit avec git.
Bibliothèque standard seulement, pour tourner tel quel sur GitHub."""
import argparse, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request

API = "https://api.openverse.org/v1"
UA = "KitMontageReels/1.0"
PAUSE = 3.5            # secondes entre deux appels à l'API (quota anonyme)
PAS_BRUITAGE = {"pronunciation", "music", "podcast", "audiobook", "news"}   # écartés d'une commande de bruitages
_dernier = [0.0]


def _get(url, binaire=False, limite=20_000_000):
    for essai in range(4):
        if not binaire:
            attente = PAUSE - (time.time() - _dernier[0])
            if attente > 0:
                time.sleep(attente)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*" if binaire else "application/json"})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read(limite + 1)
            if not binaire:
                _dernier[0] = time.time()
            if len(data) > limite:
                raise ValueError("fichier trop lourd")
            return data if binaire else json.loads(data)
        except urllib.error.HTTPError as e:
            if not binaire:
                _dernier[0] = time.time()
            if e.code in (429, 500, 502, 503, 504) and essai < 3:
                pause = min(int(e.headers.get("Retry-After") or 0) or 15 * (essai + 1), 90)
                print(f"  réponse {e.code}, nouvel essai dans {pause} s", flush=True)
                time.sleep(pause)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if essai < 3:
                time.sleep(5 * (essai + 1))
                continue
            raise


def chercher(q, media="audio", licence="cc0", categorie=None, longueur=None, source=None, page_size=20, page=1):
    """Une page de résultats. licence : cc0, by, by-sa... (plusieurs séparées par des virgules)."""
    p = {"q": q, "page_size": page_size, "page": page}
    for cle, val in (("license", licence), ("category", categorie), ("length", longueur), ("source", source)):
        if val:
            p[cle] = val
    return _get(f"{API}/{media}/?{urllib.parse.urlencode(p)}").get("results", [])


def slug(texte, n=40):
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:n].strip("-") or "son"


def fiche(r, role=None, fichier=None):
    """Ce qu'il faut garder d'un résultat pour le créditer et le retrouver."""
    return {k: v for k, v in {
        "role": role, "fichier": fichier, "id": r.get("id"), "titre": r.get("title"),
        "auteur": r.get("creator"), "auteur_url": r.get("creator_url"),
        "licence": r.get("license"), "licence_version": r.get("license_version"), "licence_url": r.get("license_url"),
        "source": r.get("source"), "page": r.get("foreign_landing_url"), "url": r.get("url"),
        "duree": round((r.get("duration") or 0) / 1000, 2) or None,
        "tags": [t.get("name") for t in r.get("tags") or [] if t.get("name")][:15],
        "attribution": r.get("attribution"),
    }.items() if v not in (None, [], "")}


def extension(r):
    ext = (r.get("filetype") or os.path.splitext(urllib.parse.urlparse(r.get("url", "")).path)[1].lstrip(".")).lower()
    return ext if re.fullmatch(r"[a-z0-9]{2,5}", ext or "") else "mp3"


def commande(chemin, sortie):
    """Pour chaque rôle de la commande : quelques recherches, tour de rôle entre elles, téléchargement des candidats."""
    cmd = json.load(open(chemin, encoding="utf-8"))
    licence = cmd.get("licence", "cc0")
    os.makedirs(sortie, exist_ok=True)
    bilan = []
    for son in cmd["sons"]:
        role, nombre, dmax = son["role"], son.get("nombre", 10), son.get("duree_max", 5)
        listes = []
        for q in son["requetes"]:
            try:
                res = chercher(q, licence=licence, categorie="sound_effect", longueur="shortest")
                if len(res) < 5:      # catégorie mal renseignée chez certaines sources
                    res += chercher(q, licence=licence, longueur="shortest")
            except Exception as e:
                print(f"::warning::{role} « {q} » : {e}", flush=True)
                res = []
            ok = [r for r in res if r.get("url") and r.get("category") not in PAS_BRUITAGE
                  and 0 < (r.get("duration") or 0) / 1000 <= dmax]
            listes.append(ok)
            print(f"{role:8} « {q} » : {len(res)} résultats, {len(ok)} retenus (moins de {dmax} s)", flush=True)
        vus, choix = set(), []
        for rang in range(max(map(len, listes), default=0)):
            for lst in listes:
                if rang < len(lst) and lst[rang]["id"] not in vus and len(choix) < nombre:
                    vus.add(lst[rang]["id"])
                    choix.append(lst[rang])
        os.makedirs(f"{sortie}/{role}", exist_ok=True)
        for i, r in enumerate(choix, 1):
            nom = f"{role}/{i:02d}-{slug(r.get('title'))}.{extension(r)}"
            try:
                with open(f"{sortie}/{nom}", "wb") as f:
                    f.write(_get(r["url"], binaire=True))
            except Exception as e:
                print(f"  {role} {r.get('id')} indisponible : {e}", flush=True)
                continue
            bilan.append(fiche(r, role, nom))
            print(f"  {nom}  {bilan[-1].get('duree')} s  {r.get('license')}  {r.get('creator')}", flush=True)
    with open(f"{sortie}/candidats.json", "w", encoding="utf-8") as f:
        json.dump({"licence": licence, "commande": cmd, "candidats": bilan}, f, ensure_ascii=False, indent=1)
    print(f"{len(bilan)} candidats téléchargés dans {sortie}")
    return 0 if bilan else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="action", required=True)
    c = sub.add_parser("chercher", help="afficher les résultats d'une recherche")
    c.add_argument("q")
    c.add_argument("--type", default="audio", choices=["audio", "images"])
    c.add_argument("--licence", default="cc0")
    c.add_argument("--categorie", default=None, help="sound_effect, music... (sons) ; photograph, illustration... (images)")
    c.add_argument("--nombre", type=int, default=10)
    c.add_argument("--duree-max", type=float, default=None)
    c.add_argument("--telecharger", metavar="DOSSIER", default=None)
    k = sub.add_parser("commande", help="télécharger les candidats d'une commande (commande.json)")
    k.add_argument("chemin")
    k.add_argument("sortie")
    a = ap.parse_args()
    if a.action == "commande":
        return commande(a.chemin, a.sortie)
    res = chercher(a.q, media=a.type, licence=a.licence, categorie=a.categorie,
                   longueur="shortest" if a.type == "audio" and a.duree_max and a.duree_max <= 30 else None)
    if a.duree_max:
        res = [r for r in res if 0 < (r.get("duration") or 0) / 1000 <= a.duree_max]
    for r in res[:a.nombre]:
        d = f"{(r.get('duration') or 0) / 1000:5.1f} s" if a.type == "audio" else f"{r.get('width')}x{r.get('height')}"
        print(f"{d}  {r.get('license'):6} {(r.get('title') or '')[:48]:48}  {r.get('creator')}  {r.get('foreign_landing_url')}")
        if a.telecharger:
            os.makedirs(a.telecharger, exist_ok=True)
            nom = f"{a.telecharger}/{slug(r.get('title'))}-{r['id'][:8]}.{extension(r)}"
            with open(nom, "wb") as f:
                f.write(_get(r["url"], binaire=True))
            with open(nom + ".json", "w", encoding="utf-8") as f:
                json.dump(fiche(r), f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
