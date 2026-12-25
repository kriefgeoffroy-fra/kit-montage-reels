#!/usr/bin/env python3
"""Les paquets de setup.sh et du calage des mots ne s'installent qu'en versions exactes, avec leurs empreintes : l'essai, sans réseau.

    python3 outils/essai_verrou.py

setup.sh et caler_mots.py ne prennent que ce que disent kit/paquets.txt et kit/paquets-whisperx.txt (refaits par verrou.py).
  1. Chaque ligne des deux listes porte une version exacte et au moins une empreinte.
  2. setup.sh (par kit/paquets.py) et caler_mots.py n'appellent pip qu'avec --require-hashes, --no-deps et --only-binary :all:,
     sauf pour torch (roues d'une version GitHub qui les porte, vérifiées par leur propre empreinte, ou index de PyTorch), installé sans ce
     qu'il demande.
  3. La liste de WhisperX est faite pour les versions de whisperx.json, et nomme ce que torch demande.
  4. paquets.txt dit à paquets.py ce que le kit demande et ce qui doit se charger, pour chaque Python et chaque machine visés.
  5. verrou.py relit chaque liste pour chaque Python visé : pip lit les conditions des dépendances pour le Python qui le fait
     tourner, et oublierait sinon un paquet que seul un autre Python demande, garderait une version qu'il refuse, ou ne prendrait
     pas un supplément. Rejoué ici sur de fausses demandes. Le délai de parution vaut pour chaque fichier.
  6. paquets.py, rejoué pour de vrai dans un environnement à part, avec de fausses roues et un pip sans réseau : il pose ce qui
     manque, remplace un paquet trop ancien pour celui qu'il vient de poser, ne pose pas le complément d'un paquet que la machine
     a déjà dans une version qui s'en passe, ni son paquet par-dessus un autre qui fournit le même module ; il refait le paquet
     dont le module ne se charge plus, retire ce qu'il venait de poser quand pip refuse en route, et s'arrête quand une empreinte
     ne correspond pas, quand la liste ne suffit pas ou quand un module ne se charge pas : « présent » ne veut pas dire
     « compatible ».
"""
import base64
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(ICI, '..', 'kit')
ECHECS = []


def dire(ok, quoi, detail=''):
    print(('OK      ' if ok else 'ÉCHEC   ') + quoi + ('' if ok or detail == '' else f' : {str(detail)[:500]}'))
    if not ok:
        ECHECS.append(quoi)
    return ok


def blocs(nom):
    """[(paquet, version, condition, [empreintes])] d'une liste ; [] si elle manque."""
    chemin = os.path.join(KIT, nom)
    if not os.path.isfile(chemin):
        return []
    lus, texte = [], open(chemin, encoding='utf-8').read().replace('\\\n', ' ')
    for ligne in texte.split('\n'):
        if not ligne.strip() or ligne.startswith('#'):
            continue
        m = re.match(r'^([a-z0-9][a-z0-9._-]*)==([0-9][0-9a-zA-Z.+!-]*)\s*(;[^-]*)?((?:\s+--hash=sha256:[0-9a-f]{64})*)\s*$', ligne)
        lus.append((m.group(1), m.group(2), (m.group(3) or '').strip(), re.findall(r'sha256:([0-9a-f]{64})', m.group(4))) if m else (ligne[:60], None, '', []))
    return lus


def lire(nom):
    return open(os.path.join(KIT, nom), encoding='utf-8').read()


def module(chemin, nom):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def roue(dossier, nom, version, demandes=(), code='', module=None):
    """Une roue minuscule, faite à la main : un module d'une ligne et ses métadonnées. Rend son chemin et son empreinte."""
    base = nom.replace('-', '_')
    info = f'{base}-{version}.dist-info'
    fichiers = {f'{module or base}.py': f'VERSION = "{version}"\n{code}',
                f'{info}/METADATA': f'Metadata-Version: 2.1\nName: {nom}\nVersion: {version}\n' + ''.join(f'Requires-Dist: {d}\n' for d in demandes),
                f'{info}/WHEEL': 'Wheel-Version: 1.0\nGenerator: essai\nRoot-Is-Purelib: true\nTag: py3-none-any\n'}
    somme = lambda t: base64.urlsafe_b64encode(hashlib.sha256(t.encode()).digest()).rstrip(b'=').decode()
    fichiers[f'{info}/RECORD'] = ''.join(f'{n},sha256={somme(t)},{len(t.encode())}\n' for n, t in fichiers.items()) + f'{info}/RECORD,,\n'
    chemin = os.path.join(dossier, f'{base}-{version}-py3-none-any.whl')
    with zipfile.ZipFile(chemin, 'w') as z:
        for n, t in fichiers.items():
            z.writestr(n, t)
    return chemin, hashlib.sha256(open(chemin, 'rb').read()).hexdigest()


def essai_paquets():
    """paquets.py pour de vrai : un environnement à part, de fausses roues, pip sans réseau (PIP_NO_INDEX, PIP_FIND_LINKS)."""
    with tempfile.TemporaryDirectory() as t:
        venv, roues = os.path.join(t, 'env'), os.path.join(t, 'roues')
        os.makedirs(roues)
        r = subprocess.run([sys.executable, '-m', 'venv', venv], capture_output=True, text=True)
        python = os.path.join(venv, 'bin', 'python3')
        if not dire(r.returncode == 0 and os.path.isfile(python), "un environnement à part se crée pour l'essai de paquets.py (python3 -m venv)", r.stderr[-300:]):
            return
        fragile = 'import kitessai_fond\nif not kitessai_fond.VERSION.startswith("1"):\n    raise ImportError("fait pour kitessai-fond 1, comme un module compilé pour une autre version")\n'
        R = {}
        for nom, version, demandes, code, du_module in (
                ('kitessai-racine', '1.0', (), '', None), ('kitessai-racine', '2.0', ('kitessai-complement==2.0', 'kitessai-fond>=2'), '', None),
                ('kitessai-complement', '2.0', (), '', None), ('kitessai-fond', '1.0', (), '', None), ('kitessai-fond', '2.0', (), '', None),
                ('kitessai-outil', '1.0', ('kitessai-fond<2',), '', None), ('kitessai-outil', '2.0', ('kitessai-fond>=1',), '', None),
                ('kitessai-voisin', '1.0', ('kitessai-fond<2', 'kitessai-absent ; extra == "plus"'), '', None),
                ('kitessai-casse', '2.0', (), 'raise ImportError("module cassé exprès")\n', None),
                ('kitessai-exigeant', '2.0', ('kitessai-nulle-part>=1', 'kitessai-ailleurs ; sys_platform == "une-autre"'), '', None),
                # un module qui ne se charge qu'avec l'ancien fond, sans le dire dans ses demandes (un cv2 compilé pour numpy 1)
                ('kitessai-fragile', '1.0', ('kitessai-fond',), fragile, None), ('kitessai-fragile', '2.0', ('kitessai-fond',), '', None),
                # le même module sous un autre nom de paquet (opencv-python pour opencv-python-headless)
                ('kitessai-outil-bis', '1.0', (), '', 'kitessai_outil'), ('kitessai-outil-ter', '1.0', (), 'raise ImportError("cassé, sous un autre nom")\n', 'kitessai_outil'),
                # un supplément : garni[plus] demande complement
                ('kitessai-gourmand', '2.0', ('kitessai-garni[plus]>=2',), '', None), ('kitessai-garni', '2.0', ('kitessai-complement==2.0 ; extra == "plus"',), '', None),
                # un paquet dont la nouvelle version ne marche qu'avec un complément qu'elle n'avait pas (sherpa-onnx 2 et son cœur)
                ('kitessai-evolue', '1.0', ('kitessai-fond<2',), '', None), ('kitessai-evolue', '2.0', ('kitessai-fond>=2', 'kitessai-noyau==2.0'), 'import kitessai_noyau\n', None),
                ('kitessai-noyau', '2.0', (), '', None),
                # un paquet abîmé, et un autre qui ne se charge pas à cause de lui
                ('kitessai-abime', '1.0', (), 'raise ImportError("abîmé exprès")\n', None), ('kitessai-abime', '2.0', (), '', None),
                ('kitessai-dependant', '2.0', ('kitessai-abime',), 'import kitessai_abime\n', None)):
            R[nom, version] = roue(roues, nom, version, demandes, code, du_module)
        noms = sorted({n for n, _ in R})
        env = {k: v for k, v in os.environ.items() if not k.startswith('PIP_')}
        env.update(PIP_NO_INDEX='1', PIP_FIND_LINKS=roues, PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_CONFIG_FILE=os.devnull)
        site = subprocess.run([python, '-c', 'import sysconfig; print(sysconfig.get_paths()["purelib"])'], capture_output=True, text=True).stdout.strip()

        def liste(nom, racines, modules, lignes, autres=''):
            """Une liste d'essai : lignes = [(paquet, version)] ou [(paquet, version, condition ou empreinte forcée)]."""
            texte = f'# une liste d\'essai\n# racines : {" ".join(racines)}\n# modules : {" ".join(modules)}\n' + (f'# autres noms : {autres}\n' if autres else '')
            for ligne in lignes:
                paquet, version, plus = (*ligne, '')[:3]
                empreinte = plus if re.fullmatch(r'[0-9a-f]{64}', plus) else R[paquet, version][1]
                condition = '' if re.fullmatch(r'[0-9a-f]{64}', plus) or not plus else f' ; {plus}'
                texte += f'{paquet}=={version}{condition} \\\n    --hash=sha256:{"f" * 64} \\\n    --hash=sha256:{empreinte}\n'
            chemin = os.path.join(t, nom)
            open(chemin, 'w', encoding='utf-8').write(texte)
            return chemin

        def jouer(avant, chemin, *options, milieu=None):
            """Remet l'environnement à nu, pose « avant » tel quel, lance paquets.py : (code, ce qu'il a dit, {paquet: version})."""
            subprocess.run([python, '-m', 'pip', 'uninstall', '-y', '-q', *noms], env=env, capture_output=True, text=True)
            if avant:
                r = subprocess.run([python, '-m', 'pip', 'install', '-q', '--no-deps', *[R[a][0] for a in avant]], env=env, capture_output=True, text=True)
                if r.returncode:
                    return -1, 'préparation : ' + r.stderr[-300:], {}
            r = subprocess.run([python, os.path.join(KIT, 'paquets.py'), *([chemin] if chemin else []), *options], env={**env, **(milieu or {})}, capture_output=True, text=True, cwd=t)
            e = subprocess.run([python, '-c', 'import json, os; from importlib import metadata\nprint(json.dumps({d.metadata["Name"]: d.version for d in metadata.distributions() '
                                               'if (d.metadata["Name"] or "").startswith("kitessai-") and not os.path.basename(str(d._path)).startswith("~")}))'], capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr, json.loads(e.stdout or '{}')

        tout = [('kitessai-complement', '2.0'), ('kitessai-fond', '2.0'), ('kitessai-outil', '2.0'), ('kitessai-racine', '2.0')]
        pleine = {n: v for n, v in tout}
        kit = liste('kit.txt', ['kitessai-racine', 'kitessai-outil'], ['kitessai_racine', 'kitessai_outil'], tout)

        code, dit, etat = jouer([], kit)
        dire(code == 0 and etat == pleine, 'machine nue : ce que le kit demande est posé, avec ce que ces paquets demandent', (code, etat, dit[-300:]))
        code2, dit2, etat2 = jouer([], kit, '--voir')
        dire(code2 == 0 and etat2 == {} and 'kitessai-racine 2.0' in dit2 and 'kitessai-outil 2.0' in dit2, "--voir dit ce qu'il poserait, sans rien installer", (code2, etat2, dit2[-300:]))
        code, dit, etat = jouer(tout, kit)
        dire(code == 0 and etat == pleine and dit.strip() == '', 'tout est déjà là : rien ne bouge, rien à dire', (code, etat, dit[-300:]))
        # « présent » ne veut pas dire « compatible » : le paquet déjà là, trop ancien pour celui qu'on vient de poser, est remplacé
        code, dit, etat = jouer([('kitessai-fond', '1.0')], kit)
        dire(code == 0 and etat == pleine and 'kitessai-fond 2.0 à la place de 1.0' in dit, 'un paquet déjà là, trop ancien pour celui qui vient d\'être posé, passe à la version de la liste', (code, etat, dit[-400:]))
        # le complément d'un paquet que la machine a déjà, dans une version qui s'en passe, n'est pas posé par-dessus
        ancienne = {'kitessai-racine': '1.0', 'kitessai-outil': '1.0', 'kitessai-fond': '1.0'}
        code, dit, etat = jouer([(n, v) for n, v in ancienne.items()], kit)
        dire(code == 0 and etat == ancienne and dit.strip() == '', "ce que la machine a déjà reste à sa version, et le complément qu'elle ne demande pas n'est pas posé", (code, etat, dit[-400:]))
        # un paquet déjà là qui n'accepte pas la nouvelle version de ce qu'on vient de remplacer suit, lui aussi
        code, dit, etat = jouer([('kitessai-outil', '1.0'), ('kitessai-fond', '1.0')], kit)
        dire(code == 0 and etat == pleine and 'kitessai-outil 2.0 à la place de 1.0' in dit, "un paquet de la liste déjà là, qui n'accepte pas ce qui vient d'être remplacé, passe à la version de la liste", (code, etat, dit[-400:]))
        # un autre paquet de la machine, hors de la liste, que ce remplacement gêne : on le dit, on n'y touche pas
        code, dit, etat = jouer([('kitessai-voisin', '1.0'), ('kitessai-fond', '1.0')], kit)
        dire(code == 0 and etat == {**pleine, 'kitessai-voisin': '1.0'} and 'à savoir : kitessai-fond est passé de 1.0 à 2.0, et kitessai-voisin 1.0' in dit and 'kitessai-absent' not in dit,
             'un paquet hors de la liste que le remplacement gêne est nommé, sans être touché', (code, etat, dit[-400:]))
        # une demande sans réponse sur un paquet qui était déjà là : à savoir, rien n'est changé
        code, dit, etat = jouer([('kitessai-racine', '1.0'), ('kitessai-outil', '1.0')], kit)
        dire(code == 0 and etat == {'kitessai-racine': '1.0', 'kitessai-outil': '1.0'} and 'déjà ainsi sur la machine' in dit and 'kitessai-fond' in dit,
             "une demande sans réponse d'un paquet qui était déjà là : dite, rien n'est changé", (code, etat, dit[-400:]))

        # un module qui ne se charge plus après un remplacement, sans que ses demandes le disent (un cv2 compilé pour l'ancien numpy) :
        # son paquet passe à la version de la liste, une fois
        avec_fragile = liste('fragile.txt', ['kitessai-racine', 'kitessai-fragile'], ['kitessai_racine', 'kitessai_fragile'], [*tout, ('kitessai-fragile', '2.0')])
        code, dit, etat = jouer([('kitessai-fragile', '1.0'), ('kitessai-fond', '1.0')], avec_fragile)
        dire(code == 0 and etat == {'kitessai-racine': '2.0', 'kitessai-complement': '2.0', 'kitessai-fond': '2.0', 'kitessai-fragile': '2.0'}
             and 'kitessai-fragile 2.0 à la place de 1.0 (son module kitessai_fragile ne se charge pas)' in dit,
             'un paquet du kit dont le module ne se charge plus après un remplacement passe à la version de la liste', (code, etat, dit[-500:]))
        # pip refuse au deuxième tour : ce que le premier venait de poser est retiré, la machine est comme avant
        boiteuse = liste('boiteuse.txt', ['kitessai-racine'], ['kitessai_racine'], [('kitessai-racine', '2.0'), ('kitessai-complement', '2.0'), ('kitessai-fond', '2.0', '0' * 64)])
        code, dit, etat = jouer([('kitessai-fond', '1.0')], boiteuse)
        dire(code == 1 and etat == {'kitessai-fond': '1.0'} and 'pip refuse' in dit and 'a été retiré (kitessai-racine)' in dit,
             'pip refuse en route : ce que ce passage venait de poser est retiré, et le script le dit', (code, etat, dit[-500:]))
        # ce paquet était déjà là, ce passage l'a remplacé, et sa nouvelle version a besoin d'un paquet qu'il vient d'ajouter : à
        # l'arrêt, ce paquet-là reste avec lui (sans quoi il ne marcherait plus du tout) ; le reste de ce qui a été ajouté part,
        # et rien de ce qui a été remplacé n'est retiré
        evoluee = liste('evoluee.txt', ['kitessai-racine', 'kitessai-casse'], ['kitessai_racine', 'kitessai_casse'],
                        [*tout[:2], ('kitessai-racine', '2.0'), ('kitessai-evolue', '2.0'), ('kitessai-noyau', '2.0'), ('kitessai-casse', '2.0')])
        code, dit, etat = jouer([('kitessai-evolue', '1.0'), ('kitessai-fond', '1.0')], evoluee)
        marche = subprocess.run([python, '-c', 'import kitessai_evolue'], capture_output=True, text=True)
        dire(code == 1 and etat == {'kitessai-fond': '2.0', 'kitessai-evolue': '2.0', 'kitessai-noyau': '2.0'} and marche.returncode == 0
             and 'a été retiré (kitessai-casse, kitessai-complement, kitessai-racine)' in dit and "parce qu'ils en ont besoin : kitessai-noyau" in dit
             and 'laissé ainsi : kitessai-evolue (1.0 avant, 2.0 maintenant), kitessai-fond (1.0 avant, 2.0 maintenant)' in dit,
             "à l'arrêt, un paquet remplacé garde ce dont sa nouvelle version a besoin, et rien de ce qui a été remplacé n'est retiré", (code, etat, marche.stderr[-200:], dit[-600:]))
        # un paquet du kit abîmé, et un autre, déjà à la version de la liste, qui ne se charge pas à cause de lui : le premier est
        # refait, puis tous les modules sont rechargés
        abimee = liste('abimee.txt', ['kitessai-abime', 'kitessai-dependant'], ['kitessai_abime', 'kitessai_dependant'], [('kitessai-abime', '2.0'), ('kitessai-dependant', '2.0')])
        code, dit, etat = jouer([('kitessai-abime', '1.0'), ('kitessai-dependant', '2.0')], abimee)
        dire(code == 0 and etat == {'kitessai-abime': '2.0', 'kitessai-dependant': '2.0'} and 'kitessai-abime 2.0 à la place de 1.0 (son module kitessai_abime ne se charge pas)' in dit,
             "un paquet du kit abîmé est refait même si un autre, à la version de la liste, ne se charge pas à cause de lui", (code, etat, dit[-500:]))
        # le reste d'une désinstallation interrompue (pip le nomme « ~... ») ne passe pas pour le paquet en place. Le reste est
        # dans un dossier qui passe devant sur le chemin : lu le premier, il tromperait à coup sûr un script qui ne l'écarte pas.
        devant = os.path.join(t, 'devant')
        os.makedirs(os.path.join(devant, '~itessai_fond-1.0.dist-info'))
        open(os.path.join(devant, '~itessai_fond-1.0.dist-info', 'METADATA'), 'w').write('Metadata-Version: 2.1\nName: kitessai-fond\nVersion: 1.0\n')
        code, dit, etat = jouer([], kit, milieu={'PYTHONPATH': devant})
        code2, dit2, etat2 = jouer(tout, kit, milieu={'PYTHONPATH': devant})
        dire(code == 0 and etat == pleine and code2 == 0 and dit2.strip() == '', "le reste d'une désinstallation interrompue ne trompe pas le script", (code, etat, dit[-300:], code2, dit2[-300:]))
        subprocess.run(['rm', '-rf', devant])
        # pip réglé pour poser ailleurs : le script le dit sans accuser un autre dossier, et ne laisse rien
        code, dit, etat = jouer([], kit, milieu={'PIP_TARGET': os.path.join(t, 'ailleurs')})
        dire(code == 1 and etat == {} and 'ce Python ne voit pas la version de la liste' in dit and 'PIP_TARGET' in dit, 'pip réglé pour poser ailleurs : dit, rien ne reste à moitié', (code, etat, dit[-400:]))
        # une liste de plus glissée par l'environnement n'entre pas
        intruse = os.path.join(t, 'intruse.txt')
        open(intruse, 'w').write(f'kitessai-voisin==1.0 --hash=sha256:{R["kitessai-voisin", "1.0"][1]}\n')
        code, dit, etat = jouer([], kit, milieu={'PIP_REQUIREMENT': intruse})
        dire(code == 0 and etat == pleine, "une liste de plus glissée par PIP_REQUIREMENT n'entre pas", (code, etat, dit[-300:]))
        # un autre paquet qui fournit le même module : le kit s'en sert, et ne pose pas le sien par-dessus
        autre_nom = liste('autre.txt', ['kitessai-outil'], ['kitessai_outil'], [('kitessai-outil', '2.0'), ('kitessai-fond', '2.0')], autres='kitessai-outil=kitessai-outil-bis,kitessai-outil-ter')
        code, dit, etat = jouer([('kitessai-outil-bis', '1.0')], autre_nom)
        dire(code == 0 and etat == {'kitessai-outil-bis': '1.0'} and dit.strip() == '', "le même module sous un autre nom de paquet : le kit s'en sert, sans poser le sien par-dessus", (code, etat, dit[-300:]))
        code, dit, etat = jouer([('kitessai-outil-ter', '1.0')], autre_nom)
        dire(code == 1 and etat == {'kitessai-outil-ter': '1.0'} and 'ne se charge pas' in dit and 'pip uninstall kitessai-outil-ter' in dit,
             "et s'il ne se charge pas, le script nomme ce paquet et le remède, sans rien poser par-dessus", (code, etat, dit[-400:]))
        # un supplément demandé : ce qu'il demande à son tour est posé
        garnie = liste('garnie.txt', ['kitessai-gourmand'], ['kitessai_gourmand'], [('kitessai-gourmand', '2.0'), ('kitessai-garni', '2.0'), ('kitessai-complement', '2.0')])
        code, dit, etat = jouer([], garnie)
        dire(code == 0 and etat == {'kitessai-gourmand': '2.0', 'kitessai-garni': '2.0', 'kitessai-complement': '2.0'}, "ce qu'un supplément demandé demande à son tour est posé", (code, etat, dit[-300:]))

        # une empreinte qui ne correspond pas : pip refuse, rien n'entre
        code, dit, etat = jouer([], liste('fausse.txt', ['kitessai-racine'], ['kitessai_racine'], [('kitessai-racine', '2.0', '0' * 64)]))
        dire(code == 1 and etat == {} and 'pip refuse' in dit, "une roue dont l'empreinte n'est pas dans la liste est refusée, et le script s'arrête", (code, etat, dit[-400:]))
        # la liste ne sert pas ce qu'un paquet posé demande sur cette machine
        code, dit, etat = jouer([], liste('courte.txt', ['kitessai-exigeant'], ['kitessai_exigeant'], [('kitessai-exigeant', '2.0')]))
        dire(code == 1 and etat == {} and 'kitessai-nulle-part' in dit and "n'est pas dans la liste" in dit and 'kitessai-ailleurs' not in dit,
             "une demande d'un paquet posé que la liste ne sert pas : le script s'arrête en la nommant, et retire ce paquet", (code, etat, dit[-400:]))
        # un module qui ne se charge pas, à la version de la liste : rien à refaire, le script s'arrête
        code, dit, etat = jouer([], liste('cassee.txt', ['kitessai-casse'], ['kitessai_casse'], [('kitessai-casse', '2.0')]))
        dire(code == 1 and 'ne se charge pas' in dit and 'module cassé exprès' in dit and 'pip uninstall kitessai-casse' in dit,
             "un module du kit qui ne se charge pas arrête le script, avec l'erreur et quoi essayer", (code, etat, dit[-400:]))
        # un Python que la liste ne connaît pas
        code, dit, etat = jouer([], liste('vieille.txt', ['kitessai-racine'], ['kitessai_racine'], [('kitessai-racine', '2.0', 'python_version == "2.7"')]))
        dire(code == 1 and etat == {} and "n'a pas de ligne pour kitessai-racine" in dit and 'PYTHONS' in dit, "pas de ligne pour ce Python : le script le dit, avec quoi faire", (code, etat, dit[-400:]))
        # une liste que le script ne donne pas telle quelle à pip : sans racines, sans empreinte, avec une ligne ou un module qui n'en sont pas
        texte = open(kit, encoding='utf-8').read()
        mauvaises = {'sans racines': texte.replace('# racines :', '# demandes :'),
                     'sans empreinte': '# racines : kitessai-racine\n# modules : kitessai_racine\nkitessai-racine==2.0 \\\n',
                     'ligne glissée': texte + f'    kitessai-voisin==1.0 --hash=sha256:{R["kitessai-voisin", "1.0"][1]}\n',
                     'option glissée': texte.replace('kitessai-fond==2.0 \\', 'kitessai-fond==2.0 --no-binary :all: \\'),
                     'module qui n\'en est pas un': texte.replace('# modules : kitessai_racine', '# modules : os;print(1)'),
                     'condition illisible': texte.replace('kitessai-fond==2.0 \\', 'kitessai-fond==2.0 ; pas une condition \\'),
                     'deux lignes pour un paquet': texte + f'kitessai-fond==1.0 \\\n    --hash=sha256:{R["kitessai-fond", "1.0"][1]}\n'}
        rendus = {}
        for quoi, contenu in mauvaises.items():
            chemin = os.path.join(t, 'mauvaise.txt')
            open(chemin, 'w', encoding='utf-8').write(contenu)
            rendus[quoi] = jouer([], chemin)
        faux = {q: (c, d[-200:], e) for q, (c, d, e) in rendus.items() if c != 1 or e != {} or 'ne se lit pas' not in d or 'Traceback' in d}
        dire(not faux, "une liste sans racines, sans empreinte, à deux lignes pour un paquet, ou qui porte autre chose qu'un paquet et ses empreintes : rien ne s'installe", faux)
        # une version que packaging ne sait pas lire : on ne sait pas, donc on ne touche à rien ; une version lisible se compare
        paquets = module(os.path.join(KIT, 'paquets.py'), 'paquets_essai')
        demande = paquets.Requirement('kitessai-fond>=2')
        dire(paquets.accepte(demande, 'pas-une-version') is True and paquets.accepte(demande, '1.0') is False and paquets.accepte(demande, '2.1') is True,
             "une version illisible ne fait rien remplacer, une version lisible se compare à la demande")
        # les options : l'aide n'installe rien, une option inconnue arrête, une liste absente se dit
        code, dit, etat = jouer([], kit, '--help')
        code2, dit2, etat2 = jouer([], kit, '--bidon')
        code3, dit3, etat3 = jouer([], os.path.join(t, 'absente.txt'))
        dire(code == 0 and etat == {} and '--voir' in dit and code2 != 0 and etat2 == {} and 'option inconnue' in dit2 and code3 != 0 and 'Traceback' not in dit3 and 'la liste ne se lit pas' in dit3,
             "--help n'installe rien, une option inconnue arrête, une liste absente se dit sans trace", (code, dit[-100:], code2, dit2[-200:], code3, dit3[-200:]))
        # un json.py ou un pip.py posé dans le dossier courant n'est pas pris à la place du vrai
        for piege in ('json.py', 'pip.py', 'importlib.py'):
            open(os.path.join(t, piege), 'w').write('raise SystemExit("PIÈGE CHARGÉ")\n')
        code, dit, etat = jouer([], kit)
        for piege in ('json.py', 'pip.py', 'importlib.py'):
            os.remove(os.path.join(t, piege))
        dire(code == 0 and etat == pleine and 'PIÈGE' not in dit, "un json.py ou un pip.py posé dans le dossier courant n'est pas pris à la place du vrai", (code, etat, dit[-300:]))


def main():
    listes = {nom: blocs(nom) for nom in ('paquets.txt', 'paquets-whisperx.txt')}
    for nom, lus in listes.items():
        faux = [b[0] for b in lus if b[1] is None or not b[3]]
        dire(len(lus) >= 5 and not faux, f'{nom} : chaque paquet a sa version exacte et ses empreintes ({len(lus)} lignes)', faux or 'liste absente ou vide')
    noms = {n: {b[0] for b in lus} for n, lus in listes.items()}
    dire({'sherpa-onnx', 'sherpa-onnx-core', 'onnxruntime', 'opencv-python-headless', 'numpy', 'pillow'} <= noms['paquets.txt'], 'paquets.txt nomme ce dont les scripts du kit ont besoin', sorted(noms['paquets.txt']))

    # 2. les appels de pip
    setup = lire('setup.sh')
    appels = [l.strip() for l in setup.split('\n') if re.search(r'\bpip3?\b', l) and not l.strip().startswith('#')]
    dire(not appels and 'python3 "${PAQUETS%.txt}.py" "$PAQUETS"' in setup, "setup.sh n'appelle plus pip lui-même : il passe par paquets.py, avec la liste", appels)
    # --only-binary :all: : sans lui, là où une roue manque, pip prend l'archive de sources et va
    # chercher de quoi la fabriquer, hors liste et sans empreinte
    paquets = lire('paquets.py')
    appels = sorted(re.findall(r"(?<![\w.])pip\('(\w+)'", paquets))
    dire(appels == ['install', 'uninstall'] and paquets.count("'-m', 'pip'") == 1
         and "return pip('install', '--require-hashes', '--no-deps', '--only-binary', ':all:', '-r', f.name)" in paquets
         and "commande = [*LANCER, '-m', 'pip', arguments[0], '--quiet', '--disable-pip-version-check']" in paquets,
         "paquets.py : pip n'installe que des lignes de la liste, avec leurs empreintes, sans rien aller chercher ni fabriquer d'autre", appels)
    caler = lire('caler_mots.py')
    appels = re.findall(r'(?<![\w.])pip\(([^\n]*)', caler.split('def installer():')[1].split('\ndef ')[0])
    faux = [a[:120] for a in appels if '"--no-deps"' not in a or ('"--require-hashes"' not in a and 'torch' not in a and 'fichiers' not in a)]
    faux += [a[:120] for a in appels if '"--require-hashes"' in a and '"--only-binary", ":all:"' not in a]
    dire(len(appels) == 3 and not faux, "caler_mots.py : torch sans ce qu'il demande, le reste par la liste et ses empreintes, sans rien fabriquer", faux or appels)
    verrou = open(os.path.join(ICI, 'verrou.py'), encoding='utf-8').read()
    dire("f.get('packagetype') == 'bdist_wheel'" in verrou, "verrou.py ne prend l'empreinte que des roues")

    # 3. la liste de WhisperX suit whisperx.json
    epingle = json.load(open(os.path.join(ICI, 'whisperx.json'), encoding='utf-8'))
    versions = {b[0]: b[1] for b in listes['paquets-whisperx.txt']}
    dire(versions.get('whisperx') == epingle['whisperx']['version'] and not {'torch', 'torchaudio'} & set(versions),
         'paquets-whisperx.txt est fait pour le WhisperX de whisperx.json, sans torch (qui a ses propres roues)', versions.get('whisperx'))
    demande = {'filelock', 'typing-extensions', 'setuptools', 'sympy', 'networkx', 'jinja2', 'fsspec', 'transformers', 'pandas', 'nltk', 'numpy'}
    dire(demande <= set(versions), "et nomme ce que torch demande, puisqu'il s'installe sans", sorted(demande - set(versions)))
    pythons = set(epingle['torch']['pythons'])
    conditions = {b[2] for b in listes['paquets-whisperx.txt'] if b[2]}
    cites = set(re.findall(r'python_version == "([0-9.]+)"', ' '.join(conditions)))
    dire(cites <= pythons, 'ses conditions ne citent que les Python de whisperx.json', sorted(cites - pythons))

    # 4. paquets.txt dit à paquets.py ce que le kit demande et ce qui doit se charger, pour chaque Python et chaque machine visés
    outil = module(os.path.join(ICI, 'verrou.py'), 'verrou')
    poseur = module(os.path.join(KIT, 'paquets.py'), 'paquets')
    racines, modules, autres, epingles = poseur.lire(os.path.join(KIT, 'paquets.txt'))
    attendues = [outil.nom_de(outil.Requirement(d).name) for d in outil.LISTES['paquets.txt']['demandes']]
    dire(racines == attendues and modules == outil.LISTES['paquets.txt']['modules'] and len(modules) == len(racines) and autres == outil.LISTES['paquets.txt']['autres'],
         'paquets.txt nomme ses racines, ses modules et leurs autres noms, ceux de verrou.py', (racines, modules, autres))
    dire(all(not l.startswith('#') or 'chacune de ses roues parues avant cette date' in l or not 'empreinte' in l for nom in listes for l in lire(nom).split('\n')[:6]),
         "l'en-tête des deux listes dit ce qu'elles portent : les roues parues avant le délai")
    trous = []
    for python in outil.PYTHONS:
        for machine in outil.MACHINES:
            for racine in attendues:
                valent = [b for b in listes['paquets.txt'] if b[0] == racine and (not b[2] or outil.Requirement('x ' + b[2]).marker.evaluate(next(outil.milieux(python, machine))))]
                if len(valent) != 1:
                    trous.append(f'{racine} pour Python {python} sur {machine} : {len(valent)} ligne(s)')
    dire(not trous, 'chaque racine a une ligne, et une seule, pour chaque Python et chaque machine visés', trous[:6])
    dire(all(r in epingles for r in racines), f'et paquets.py lit la liste sur ce Python ({len(epingles)} paquets)', sorted(set(racines) - set(epingles)))

    # 5. les dépendances que pip oublierait pour un autre Python que le sien
    demande_par = {'a': (['b>=1 ; python_version < "3.12"', 'Typing_Extensions>=4', 'c ; extra == "x"', 'd ; platform_machine == "aarch64"',
                          'e ; sys_platform == "win32"', 'f ; python_full_version < "3.11.3"', 'g>=2 ; python_version >= "3.14"'], [])}
    presents = {'a': '1.0', 'typing-extensions': '4.12.0'}
    vus = {(p, m): sorted(x.split(' ')[0] for x in outil.oublies(demande_par, presents, p, m)) for p in ('3.11', '3.12', '3.13', '3.14') for m in ('x86_64', 'aarch64')}
    attendu = {('3.11', 'x86_64'): ['b', 'f'], ('3.11', 'aarch64'): ['b', 'd', 'f'], ('3.12', 'x86_64'): [], ('3.12', 'aarch64'): ['d'],
               ('3.13', 'x86_64'): [], ('3.13', 'aarch64'): ['d'], ('3.14', 'x86_64'): ['g'], ('3.14', 'aarch64'): ['d', 'g']}
    dire(vus == attendu, 'verrou.py voit le paquet que seul un autre Python, ou une autre machine, demande', {k: v for k, v in vus.items() if v != attendu[k]})
    avec = outil.oublies({'a': (['c ; extra == "x"', 'h', 'i ; extra != "x"'], ['x'])}, {'a': '1.0'}, '3.13', 'x86_64')
    dire(sorted(x.split(' ')[0] for x in avec) == ['c', 'h', 'i'], "et ce qu'un supplément demandé ajoute, comme une demande sans condition absente de la liste", avec)
    dire(outil.oublies({'a': (['b ; python_version < "3.12"'], [])}, {'a': '1.0', 'b': '2.0'}, '3.11', 'x86_64') == [], 'rien à dire quand le paquet est dans la liste')
    # un paquet présent se regarde aussi : sa version hors borne, ou un supplément que pip n'a pas pris
    borne = {'a': (['numpy<2.5 ; python_version < "3.12"', 'jinja2[i18n] ; python_version < "3.12"'], []), 'jinja2': ([], [])}
    retenus = {'a': '1.0', 'numpy': '2.5.5', 'jinja2': '3.1.6'}
    vus = [outil.oublies(borne, retenus, p, 'x86_64') for p in ('3.11', '3.13')]
    dire(len(vus[0]) == 2 and vus[0][0].startswith('numpy 2.5.5 hors de ce que demande a') and vus[0][1].startswith('jinja2[i18n] (demandé par a') and vus[1] == [],
         "verrou.py voit la version retenue qu'un autre Python refuse, et le supplément que pip n'a pas pris", vus)
    dire(outil.oublies({'a': (['jinja2[i18n]'], []), 'jinja2': ([], ['I18N'])}, {'a': '1.0', 'jinja2': '3.1.6'}, '3.13', 'x86_64') == [], 'rien à dire quand le supplément a été pris')
    dire(outil.oublies({'a': (['b ; python_full_version == "3.12.7"'], [])}, {'a': '1.0'}, '3.12', 'x86_64') != []
         and outil.oublies({'a': (['b ; platform_release ~= "une.version.illisible"'], [])}, {'a': '1.0'}, '3.12', 'x86_64') != [],
         "une condition sur une version corrective précise, ou qui ne s'évalue pas, ne fait rien oublier")
    # le délai de parution vaut pour chaque fichier : une roue ajoutée après coup à une version ancienne n'entre pas
    fichiers = [{'packagetype': 'bdist_wheel', 'upload_time_iso_8601': '2026-11-01T10:00:00.000000Z', 'digests': {'sha256': 'a'}},
                {'packagetype': 'bdist_wheel', 'upload_time_iso_8601': '2026-12-24T10:00:00.000000Z', 'digests': {'sha256': 'b'}},
                {'packagetype': 'bdist_wheel', 'upload_time': '2026-12-10T23:59:59', 'digests': {'sha256': 'c'}},
                {'packagetype': 'bdist_wheel', 'digests': {'sha256': 'd'}},
                {'packagetype': 'sdist', 'upload_time_iso_8601': '2026-11-01T10:00:00.000000Z', 'digests': {'sha256': 'e'}}]
    fichiers += [{'packagetype': 'bdist_wheel', 'upload_time_iso_8601': '2026-12-10T23:00:00-10:00', 'digests': {'sha256': 'f'}},   # le 11 à 9 h en UTC
                 {'packagetype': 'bdist_wheel', 'upload_time_iso_8601': '2026-12-11T02:00:00+03:00', 'digests': {'sha256': 'g'}},   # le 10 à 23 h en UTC
                 {'packagetype': 'bdist_wheel', 'upload_time': '2026-12-11 05:00:00', 'digests': {'sha256': 'h'}},
                 {'packagetype': 'bdist_wheel', 'upload_time': '2026-12-10', 'digests': {'sha256': 'i'}},
                 {'packagetype': 'bdist_wheel', 'upload_time_iso_8601': '2026-11-01T10:00:00Z', 'yanked': True, 'digests': {'sha256': 'j'}},
                 {'packagetype': 'bdist_wheel', 'upload_time_iso_8601': 'pas une date', 'digests': {'sha256': 'k'}}]
    gardees = [f['digests']['sha256'] for f in outil.roues_gardees(fichiers, '2026-12-11T00:00:00Z')]
    dire(gardees == ['a', 'c', 'g'], "verrou.py ne prend l'empreinte que des roues parues avant le délai, fichier par fichier, sans les fichiers retirés", gardees)
    illisible = outil.oublies({'a': (['pas une demande !!', 'b'], [])}, {'a': '1.0', 'b': '1.0'}, '3.13', 'x86_64')
    dire(len(illisible) == 1 and illisible[0].startswith('une demande illisible de a'), 'une demande que verrou.py ne sait pas lire arrête la liste, sans trace', illisible)
    dire(outil.oublies({'a': (['b ; python_full_version == "3.12.45"', 'c ; platform_release >= "9"'], [])}, {'a': '1.0'}, '3.12', 'x86_64') != []
         and len(outil.oublies({'a': (['b ; python_full_version == "3.12.45"', 'c ; platform_release >= "9"'], [])}, {'a': '1.0'}, '3.12', 'x86_64')) == 2,
         'une version corrective lointaine ou un noyau récent ne font rien oublier')
    corps = verrou.split('def liste(')[1].split('\ndef ')[0]
    dire('oublies(demande_par, trouves, python, machine)' in corps and 'sys.exit(' in corps.split('oublies(demande_par')[1][:400]
         and 'empreintes(paquet, version, avant)' in corps,
         "verrou.py relit chaque liste pour chaque Python et chaque machine, et s'arrête s'il y manque un paquet")

    # 6. paquets.py pour de vrai
    essai_paquets()
    print(f'\n{len(ECHECS)} échec(s)' if ECHECS else '\nTout passe.')
    return 1 if ECHECS else 0


if __name__ == '__main__':
    sys.exit(main())
