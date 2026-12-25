#!/usr/bin/env python3
"""Installe les paquets Python du kit d'après leur liste (paquets.txt, à côté de ce script) : versions exactes et empreintes.

    python3 paquets.py [LISTE]           installe ce qu'il faut, puis vérifie que les modules du kit se chargent
    python3 paquets.py [LISTE] --voir    dit ce qu'il poserait d'abord, sans rien installer

Ce script ne donne à pip que des lignes de la liste, avec leurs empreintes, et jamais ce qu'un paquet demande de lui-même
(--require-hashes, --no-deps, des roues seulement) : un fichier qui n'est pas dans la liste n'entre pas. La configuration de pip
reste celle de la machine (miroir, proxy, certificats) : si elle ajoute elle-même une liste de paquets (« requirement » dans
pip.conf), ces paquets entrent aussi, avec les empreintes que cette liste leur donne.

Ce qui est posé, tour après tour, jusqu'à ce que plus rien ne manque :
  - les paquets que le kit demande (la ligne « # racines : » de la liste) et que la machine n'a pas, ni sous ce nom ni sous un
    autre qui fournit le même module (la ligne « # autres noms : » : opencv-python pour opencv-python-headless) ;
  - ce qu'un paquet de la liste en place demande et qui manque, ou qui est là dans une version qu'il n'accepte pas.
Un paquet déjà là reste à sa version, sauf dans trois cas, toujours dits à l'écran : un paquet de la liste en place ne
l'accepte pas (un numpy trop ancien pour le scipy qui vient d'être posé) ; il n'accepte pas lui-même la version d'un paquet que
ce script vient de remplacer ; ou c'est un paquet que le kit demande et son module ne se charge pas (un opencv compilé pour
l'ancien numpy). Il passe alors à la version de la liste. Un paquet de la liste que rien ne demande n'est pas posé : le
complément d'un paquet que la machine a déjà, dans une version qui s'en passe, ne ferait que le casser.

À la fin, les modules du kit (la ligne « # modules : ») sont chargés un par un, dans un Python à part. Le script sort avec le
code 1, en nommant ce qui ne va pas, si pip refuse, si une demande d'un paquet de la liste reste sans réponse, ou si un module
ne se charge toujours pas. Quand il s'arrête ainsi en cours de route, les paquets que ce passage venait d'ajouter sont retirés,
pour ne pas laisser des paquets qui ne vont pas ensemble ; sauf ceux dont a besoin un paquet qu'il a remplacé, qui restent avec
lui. Un paquet remplacé garde sa nouvelle version (l'ancienne n'est pas dans la liste), et le script le dit. La liste se refait
avec outils/verrou.py (à côté de kit/).
"""
import json
import os
import platform
import re
import subprocess
import sys
import tempfile

try:                                                 # packaging : seul, ou tel que pip l'embarque
    from packaging.markers import Marker
    from packaging.requirements import Requirement
    from packaging.version import Version
except ImportError:
    try:
        from pip._vendor.packaging.markers import Marker
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.version import Version
    except ImportError:
        sys.exit("paquets : ce Python n'a pas pip (python3 -m pip). L'installer, puis relancer.")

ICI = os.path.dirname(os.path.abspath(__file__))
PYTHON = f'{sys.version_info.major}.{sys.version_info.minor}'
# Les Python à part que ce script lance (pip, l'état de la machine, le chargement des modules) : sans le dossier courant en tête
# de leur chemin, pour qu'un json.py ou un pip.py posé là ne prenne pas la place du vrai (-P, connu depuis Python 3.11).
LANCER = [sys.executable] + (['-P'] if sys.version_info >= (3, 11) else [])
MARQUE = '@@paquets-etat@@'

# Ce que la machine a, lu par un Python à part : celui-ci ne voit pas forcément le dossier où pip vient de poser un paquet.
# Pour un nom, le premier dossier de métadonnées trouvé sur le chemin compte (un numpy posé par pip passe devant celui du
# système), sauf les restes d'une désinstallation interrompue, que pip nomme « ~... » et qu'il écarte lui aussi.
ETAT = '''
import json, os, re
from importlib import metadata
etat = {}
for d in metadata.distributions():
    try:
        dossier = str(getattr(d, "_path", ""))
        if os.path.basename(dossier)[:1] == "~":
            continue
        nom = re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower()
        if nom not in etat:
            etat[nom] = {"version": str(d.version), "demandes": list(d.requires or []), "dossier": dossier}
    except Exception:
        continue
print("\\n''' + MARQUE + '''" + json.dumps(etat))
'''


def nom_de(paquet):
    """Le nom d'un paquet tel que la liste l'écrit : « Typing_Extensions » et « typing.extensions » sont typing-extensions."""
    return re.sub(r'[-_.]+', '-', paquet).lower()


def illisible(chemin, quoi):
    sys.exit(f'paquets : {chemin} ne se lit pas ({quoi}). Refaire la liste avec outils/verrou.py.')


def lire(chemin):
    """La liste, pour ce Python et cette machine : (racines, modules, autres noms, {nom: (version, ses lignes pour pip)}).
    Rien n'est donné à pip tel qu'il est écrit dans le fichier : chaque ligne est relue (un nom, une version exacte, une
    condition, des empreintes), puis réécrite."""
    try:
        lignes = open(chemin, encoding='utf-8').read().split('\n')
    except OSError as e:
        sys.exit(f'paquets : la liste ne se lit pas ({e}). Copier tout le dossier kit, pas seulement ses scripts.')
    racines, modules, autres, blocs = [], [], {}, []
    for ligne in lignes:
        if ligne.startswith('#'):
            m = re.match(r'# (racines|modules|autres noms) : (.*)', ligne)
            if not m:
                continue
            for mot in m.group(2).split():
                if m.group(1) == 'racines' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', mot):
                    racines.append(nom_de(mot))
                elif m.group(1) == 'modules' and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*', mot):
                    modules.append(mot)
                elif m.group(1) == 'autres noms' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*=[A-Za-z0-9][A-Za-z0-9._,-]*', mot):
                    autres[nom_de(mot.split('=')[0])] = [nom_de(a) for a in mot.split('=')[1].split(',') if a]
                else:
                    illisible(chemin, f'« {mot[:60]} » dans la ligne « {m.group(1)} »')
        elif ligne.strip():
            tete = re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9.+!_-]*)(?: ; (.+?))? \\', ligne)
            somme = re.fullmatch(r'    --hash=sha256:([0-9a-f]{64})( \\)?', ligne)
            if tete:
                blocs.append([tete.group(1), tete.group(2), tete.group(3), []])
            elif somme and blocs:
                blocs[-1][3].append(somme.group(1))
            else:
                illisible(chemin, f'ligne « {ligne.strip()[:60]} »')
    if len(modules) != len(racines):
        illisible(chemin, 'autant de modules que de racines attendus')
    epingles = {}
    for paquet, version, condition, sommes in blocs:
        if not sommes:
            illisible(chemin, f'{paquet} sans empreinte')
        try:
            vaut = condition is None or Marker(condition).evaluate()
        except Exception:
            illisible(chemin, f'condition de {paquet}')
        if not vaut:
            continue
        nom = nom_de(paquet)
        if nom in epingles:
            illisible(chemin, f'deux lignes valent pour {nom} sur ce Python')
        epingles[nom] = (version, f'{nom}=={version}' + (f' ; {condition}' if condition else '') + ' \\\n'
                         + ' \\\n'.join(f'    --hash=sha256:{s}' for s in sommes) + '\n')
    return racines, modules, autres, epingles


def etat_machine():
    """{paquet: {version, demandes, dossier}} pour tout ce que ce Python voit."""
    r = subprocess.run([*LANCER, '-c', ETAT], capture_output=True, text=True)
    try:
        if r.returncode or MARQUE not in r.stdout:
            raise ValueError
        return json.loads(r.stdout.rsplit(MARQUE, 1)[1])
    except ValueError:
        sys.exit('paquets : les paquets en place ne se lisent pas.\n' + fin_de(r.stderr or r.stdout))


def fin_de(texte, lignes=12):
    """Les dernières lignes de ce qu'un programme a dit, entières."""
    return '\n'.join((texte or '').strip().split('\n')[-lignes:])


def accepte(demande, version):
    """La version en place convient-elle à cette demande ? Une version que packaging ne sait pas lire : on ne sait pas, et on
    ne touche à rien (le chargement des modules tranchera)."""
    try:
        Version(version)
        return demande.specifier.contains(version, prereleases=True)
    except Exception:
        return True


def supplements_demandes(etat, epingles):
    """Les suppléments que les paquets de la liste en place demandent les uns aux autres : {paquet: {supplément}}. « t[plus] »
    demandé par un paquet fait compter ce que t demande pour « plus »."""
    vus = {}
    for _ in range(len(epingles) + 1):
        avant = {k: set(v) for k, v in vus.items()}
        for nom in epingles:
            if nom in etat:
                for cible, demande, _ in demandes(etat, nom, vus.get(nom, ())):
                    vus.setdefault(cible, set()).update(nom_de(s) for s in demande.extras)
        if vus == avant:
            break
    return vus


def demandes(etat, nom, supplements=()):
    """Ce qu'un paquet en place demande sur ce Python : (le nom demandé, la demande lue, la demande telle qu'elle est écrite)."""
    for ecrit in etat[nom]['demandes']:
        try:
            d = Requirement(ecrit)
            vaut = d.marker is None or any(d.marker.evaluate({'extra': s}) for s in ['', *sorted(supplements)])
        except Exception:             # une demande que packaging ne sait pas lire : rien à en tirer
            continue
        if vaut:
            yield nom_de(d.name), d, ecrit


def servie(racine, etat, autres):
    """Le paquet qui fournit ce que le kit demande sous ce nom : lui-même, ou un autre nom du même module ; None s'il manque."""
    return next((n for n in [racine, *autres.get(racine, [])] if n in etat), None)


def plan(etat, racines, autres, epingles, poses):
    """Ce qu'il reste à poser ({nom: pourquoi}), ce qui arrête (une demande que la liste ne sait pas servir) et ce qui est
    seulement à savoir. poses : ce que ce script a déjà posé, {nom: sa version d'avant, ou None s'il manquait}."""
    a_poser, arrets, notes = {}, [], []
    for racine in racines:
        if servie(racine, etat, autres) is None:
            a_poser[racine] = ''
    supplements = supplements_demandes(etat, epingles)
    for nom in sorted(epingles):
        if nom not in etat:
            continue
        version = etat[nom]['version']
        de_la_liste = version == epingles[nom][0]
        for cible, demande, ecrit in demandes(etat, nom, supplements.get(nom, ())):
            en_place = etat.get(cible, {}).get('version')
            if en_place is not None and accepte(demande, en_place):
                continue
            quoi = f'{nom} {version} demande {ecrit}, ' + (f'la machine a {cible} {en_place}' if en_place else f'{cible} manque')
            if cible in epingles and en_place != epingles[cible][0] and accepte(demande, epingles[cible][0]):
                a_poser.setdefault(cible, quoi)
            elif not de_la_liste and cible in poses:
                a_poser.setdefault(nom, quoi)
            elif de_la_liste:
                arrets.append(quoi + (f' ; la liste porte {cible} {epingles[cible][0]}' if cible in epingles else f" ; {cible} n'est pas dans la liste"))
            else:
                notes.append(quoi + " : déjà ainsi sur la machine, rien n'est changé")
    return a_poser, arrets, notes


def pip(*arguments):
    """pip pour ce Python. Rend ce qu'il a dit s'il a refusé, rien sinon. --break-system-packages : sur le Python du système,
    pip refuse sans lui ; un pip plus ancien ne le connaît pas. PIP_REQUIREMENT ajouterait une liste à la nôtre."""
    milieu = {k: v for k, v in os.environ.items() if k.upper() != 'PIP_REQUIREMENT'}
    commande = [*LANCER, '-m', 'pip', arguments[0], '--quiet', '--disable-pip-version-check']
    r = subprocess.run([*commande, '--break-system-packages', *arguments[1:]], capture_output=True, text=True, env=milieu)
    if r.returncode and 'no such option' in (r.stderr or '').lower():
        r = subprocess.run([*commande, *arguments[1:]], capture_output=True, text=True, env=milieu)
    return fin_de(r.stderr or r.stdout or 'pip est sorti sans rien dire') if r.returncode else ''


def poser(lignes):
    """pip install, avec ces seules lignes de la liste."""
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(''.join(lignes))
    try:
        return pip('install', '--require-hashes', '--no-deps', '--only-binary', ':all:', '-r', f.name)
    finally:
        os.unlink(f.name)


def charge(module):
    """Le module se charge-t-il, dans un Python à part ? Rend l'erreur, ou rien."""
    r = subprocess.run([*LANCER, '-c', f'import {module}'], capture_output=True, text=True)
    return fin_de(r.stderr or 'erreur sans message', 4) if r.returncode else ''


class Passage:
    """Un passage du script : ce qu'il a posé, et l'état de la machine à mesure."""

    def __init__(self, racines, modules, autres, epingles):
        self.racines, self.modules, self.autres, self.epingles = racines, modules, autres, epingles
        self.etat = etat_machine()
        self.poses = {}                 # {nom: sa version d'avant, ou None s'il manquait}

    def defaire(self):
        """Retire les paquets que ce passage a ajoutés, sauf ceux dont a besoin un paquet qu'il a remplacé, et dit où en est la
        machine. Un paquet remplacé n'est jamais retiré, et ne peut pas revenir à sa version d'avant, qui n'est pas dans la
        liste : sans ce qu'elle demande, de proche en proche, sa nouvelle version ne marcherait plus du tout."""
        neufs = {n for n, avant in self.poses.items() if avant is None}
        remplaces = {n: avant for n, avant in self.poses.items() if avant is not None}
        supplements = supplements_demandes(self.etat, self.epingles)
        gardes, a_voir = set(), list(remplaces)
        while a_voir:
            nom = a_voir.pop()
            for cible, _, _ in demandes(self.etat, nom, supplements.get(nom, ())) if nom in self.etat else ():
                if cible in neufs and cible not in gardes:
                    gardes.add(cible)
                    a_voir.append(cible)
        a_retirer = sorted(neufs - gardes)
        dit = ''
        if a_retirer:
            refus = pip('uninstall', '--yes', *a_retirer)
            dit = ("\nCe que ce passage venait de poser n'a pas pu être retiré (" if refus else '\nCe que ce passage venait de poser a été retiré (') + ', '.join(a_retirer) + ').'
        if remplaces:
            dit += '\nDéjà remplacé, et laissé ainsi : ' + ', '.join(f'{n} ({avant} avant, {self.epingles[n][0]} maintenant)' for n, avant in sorted(remplaces.items())) + '.'
        if gardes:
            dit += '\nGardé avec eux, parce qu\'ils en ont besoin : ' + ', '.join(sorted(gardes)) + '.'
        return dit

    def installer(self, a_poser):
        sans_ligne = sorted(n for n in a_poser if n not in self.epingles)
        if sans_ligne:
            sys.exit(f'paquets : la liste n\'a pas de ligne pour {", ".join(sans_ligne)} sur Python {PYTHON} ({platform.machine()}). '
                     'Ajouter ce Python à PYTHONS dans outils/verrou.py, relancer cet outil, puis ce script.' + self.defaire())
        for nom in sorted(a_poser):
            avant = self.etat.get(nom, {}).get('version')
            print(f'paquets : {nom} {self.epingles[nom][0]}' + (f' à la place de {avant} ({a_poser[nom]})' if avant else ''), flush=True)
        refus = poser([self.epingles[nom][1] for nom in sorted(a_poser)])
        avant = {nom: self.etat.get(nom, {}).get('version') for nom in a_poser}
        self.etat = etat_machine()
        for nom in a_poser:             # ce que pip a vraiment posé avant de refuser compte aussi
            if self.etat.get(nom, {}).get('version') == self.epingles[nom][0] and avant[nom] != self.epingles[nom][0]:
                self.poses.setdefault(nom, avant[nom])
        if refus:
            sys.exit('paquets : pip refuse.\n' + refus + self.defaire() + "\nSi pip ne peut pas retirer un paquet posé par le système, travailler "
                     'dans un environnement à part : python3 -m venv ~/kit-env, puis ~/kit-env/bin/python3 pour ce script et ceux du kit.')
        ailleurs = sorted(f'{nom} : ce Python ' + (f'lit la version {self.etat[nom]["version"]} dans {self.etat[nom]["dossier"]}' if nom in self.etat else 'ne lit aucune version')
                          for nom in a_poser if self.etat.get(nom, {}).get('version') != self.epingles[nom][0])
        if ailleurs:
            sys.exit('paquets : pip a fini sans erreur, mais ce Python ne voit pas la version de la liste.\n  ' + '\n  '.join(ailleurs)
                     + '\nUn autre dossier passe peut-être devant, ou pip est réglé pour poser ailleurs (PIP_TARGET, PIP_DRY_RUN).' + self.defaire())

    def converger(self, voir=False):
        """Pose ce que les racines et les paquets en place demandent, jusqu'à ce que plus rien ne manque. Rend ce qui est à savoir."""
        for _ in range(len(self.epingles) + 2):
            a_poser, arrets, notes = plan(self.etat, self.racines, self.autres, self.epingles, self.poses)
            if not a_poser:
                if arrets:
                    sys.exit('paquets : la liste ne suffit pas sur cette machine.\n  ' + '\n  '.join(arrets) + self.defaire()
                             + '\nLa refaire avec outils/verrou.py, ou régler ces paquets à la main.')
                return notes
            if voir:
                for nom in sorted(a_poser):
                    avant = self.etat.get(nom, {}).get('version')
                    print(f'paquets : {nom} {self.epingles.get(nom, ("sans ligne dans la liste",))[0]}' + (f' à la place de {avant} ({a_poser[nom]})' if avant else ''))
                print("paquets : rien n'est installé (--voir). Ce que ces paquets demandent à leur tour se verra à l'installation.")
                return None
            self.installer(a_poser)
        sys.exit('paquets : il reste toujours quelque chose à poser (' + ', '.join(sorted(a_poser)) + '). La liste se contredit : la refaire avec outils/verrou.py.' + self.defaire())

    def modules_charges(self):
        """Charge les modules du kit un par un. Une racine dont le module ne se charge pas, et qui n'est pas à la version de la
        liste, y passe une fois, puis tous les modules sont rechargés : un autre ne se chargeait peut-être pas à cause d'elle.
        Quand plus rien ne peut être refait, le script s'arrête en nommant chaque module qui ne se charge pas et son erreur."""
        refaites = set()
        while True:
            rates = [(racine, module, erreur) for racine, module in zip(self.racines, self.modules) for erreur in [charge(module)] if erreur]
            if not rates:
                return
            a_refaire, restent = {}, []
            for racine, module, erreur in rates:
                fournie = servie(racine, self.etat, self.autres)
                version = self.etat.get(fournie, {}).get('version') if fournie else None
                if fournie == racine and racine in self.epingles and version != self.epingles[racine][0] and racine not in refaites:
                    a_refaire[racine] = f'son module {module} ne se charge pas'
                else:
                    if fournie and fournie != racine:
                        remede = f' Il vient de {fournie} {version}, que la liste ne connaît pas : le retirer (python3 -m pip uninstall {fournie}), puis relancer.'
                    elif fournie:   # déjà à la version de la liste, ou déjà refait : ce script ne le reposera pas de lui-même
                        remede = f" Si c'est son installation qui est abîmée, le retirer (python3 -m pip uninstall {fournie}), ou retirer le paquet que l'erreur nomme, puis relancer."
                    else:
                        remede = ''
                    restent.append(f'{module} ({fournie or racine} {version or "absent"}) :{remede}\n    ' + erreur.replace('\n', '\n    '))
            if not a_refaire:
                sys.exit('paquets : un module du kit ne se charge pas.\n  ' + '\n  '.join(restent) + self.defaire())
            self.installer(a_refaire)
            refaites.update(a_refaire)
            self.converger()


def main():
    arguments = sys.argv[1:]
    if '-h' in arguments or '--help' in arguments:
        print(__doc__)
        return 0
    inconnues = [a for a in arguments if a.startswith('-') and a != '--voir']
    chemins = [a for a in arguments if not a.startswith('-')]
    if inconnues or len(chemins) > 1:
        sys.exit('paquets : ' + (f'option inconnue ({inconnues[0]})' if inconnues else 'une seule liste à la fois') + '. Usage : python3 paquets.py [LISTE] [--voir]')
    voir = '--voir' in arguments
    chemin = chemins[0] if chemins else os.path.join(ICI, 'paquets.txt')
    racines, modules, autres, epingles = lire(chemin)
    if not racines:
        illisible(chemin, 'il ne nomme pas les paquets que le kit demande, « # racines : »')
    passage = Passage(racines, modules, autres, epingles)
    notes = passage.converger(voir)
    if notes is None:
        return 0
    if not voir:
        passage.modules_charges()
        notes = plan(passage.etat, racines, autres, epingles, passage.poses)[2]
    for note in notes:
        print('paquets, à savoir : ' + note)
    # ce que la machine avait déjà, hors de la liste, et qui n'accepte pas la nouvelle version d'un paquet remplacé
    etat = passage.etat
    for nom, avant in sorted(passage.poses.items()):
        for autre in sorted(etat) if avant else []:
            if autre in epingles:
                continue
            for cible, demande, ecrit in demandes(etat, autre):
                if cible == nom and not accepte(demande, etat[nom]['version']):
                    print(f'paquets, à savoir : {nom} est passé de {avant} à {etat[nom]["version"]}, et {autre} {etat[autre]["version"]}, déjà sur la machine, '
                          f"demande {ecrit}. S'il sert ailleurs, préférer un environnement à part (python3 -m venv).")
    return 0


if __name__ == '__main__':
    sys.exit(main())
