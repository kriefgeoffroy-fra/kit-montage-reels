#!/usr/bin/env python3
"""Refait les listes de paquets du kit : versions exactes et empreintes, pour que pip n'installe rien d'autre.

    python3 outils/verrou.py            refait les deux listes
    python3 outils/verrou.py --voir     dit ce qui changerait, sans rien écrire

  - kit/paquets.txt : ce que setup.sh installe par kit/paquets.py (sherpa-onnx, onnxruntime, opencv, numpy, pillow, scipy,
    fonttools et ce qu'ils demandent). Ses lignes « # racines : », « # modules : » et « # autres noms : » disent à paquets.py ce
    que le kit demande, ce qui doit se charger à la fin, et sous quels autres noms un même module peut déjà être là ;
  - kit/paquets-whisperx.txt : ce que caler_mots.py installe dans son environnement à côté de torch (whisperx, transformers,
    pandas, nltk, numpy et ce qu'ils demandent).

Sans version exacte, une version piégée parue juste avant un montage s'installerait avec le reste. Ici, pip résout pour chaque
Python de la liste, sur Linux (PC et ARM), en ne regardant que les versions publiées depuis plus de deux semaines, et
l'empreinte de chaque roue de chaque version retenue est prise sur pypi.org (les roues seulement :
pip n'a alors rien à fabriquer ; et seulement celles qui ont paru avant ce délai : une roue ajoutée hier à une version ancienne
n'entre pas). Un paquet qui n'est pas dans la liste, ou dont le fichier a changé, est refusé à l'installation.

pip lit les conditions des dépendances (« ; python_version < "3.12" ») pour le Python qui le fait tourner, pas pour celui qu'on lui
nomme : résolue depuis un Python 3.13, une liste pour 3.11 oublierait un paquet que seul 3.11 demande, ou garderait une version
que 3.11 refuse. Chaque liste est donc relue pour chaque Python et chaque machine visés, et l'outil s'arrête s'il y manque un
paquet, si une version retenue sort de ce qu'un autre paquet demande, ou si un supplément demandé n'a pas été pris (oublies).
Seule exception : whisperx lui-même, pris exprès sans ce qu'il demande (« seuls »), dont les demandes ne sont pas relues.

À relancer quand paquets.py ou pip refuse une installation (un Python plus récent que ceux de la liste : l'ajouter à PYTHONS, pour
paquets.txt ; la liste de WhisperX suit les Python de whisperx.json, là où torch a ses roues), quand whisperx.json change, et une
fois par mois. Il faut : pip 26 ou plus, le réseau. Son essai, sans réseau : python3 outils/essai_verrou.py
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

try:                                                 # packaging : seul, ou tel que pip l'embarque
    from packaging.requirements import Requirement
except ImportError:
    from pip._vendor.packaging.requirements import Requirement

ICI = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(ICI, '..', 'kit')
PYTHONS = ['3.11', '3.12', '3.13', '3.14']
MACHINES = ['x86_64', 'aarch64']
# les étiquettes de roues qu'un Linux récent accepte (glibc 2.17 à 2.39) : pip ne les déduit pas quand on lui nomme une machine
GLIBC = ['manylinux2014'] + [f'manylinux_2_{n}' for n in (17, 24, 26, 27, 28, 31, 34, 35, 36, 39)]
DELAI_JOURS = 14
EPINGLE = json.load(open(os.path.join(ICI, 'whisperx.json'), encoding='utf-8'))
LISTES = {
    # scipy et fonttools : des scripts de la série et des outils s'en servent (voix_nette.py, sons.py, oreilles.py, charte.py).
    # Certaines machines les ont déjà : ils y restent tant qu'ils conviennent. modules : ce que paquets.py charge à la fin, pour
    # s'assurer que ces paquets vont ensemble (un par demande, dans le même ordre). autres : les paquets qui fournissent le même
    # module sous un autre nom ; si la machine a l'un d'eux, paquets.py ne pose pas le sien par-dessus.
    'paquets.txt': {'demandes': ['sherpa-onnx', 'onnxruntime', 'opencv-python-headless', 'numpy', 'pillow', 'scipy', 'fonttools'], 'sans': [],
                    'modules': ['sherpa_onnx', 'onnxruntime', 'cv2', 'numpy', 'PIL', 'scipy.signal', 'fontTools'],
                    'autres': {'opencv-python-headless': ['opencv-python', 'opencv-contrib-python', 'opencv-contrib-python-headless'],
                               'onnxruntime': ['onnxruntime-gpu', 'onnxruntime-openvino'], 'pillow': ['pillow-simd']},
                    'tete': 'Les paquets que setup.sh installe, et ce qu\'ils demandent.'},
    # torch et torchaudio viennent d'une version GitHub qui les porte (WHISPERX_DEPOT), avec leur empreinte, vérifiée par
    # caler_mots.py ; à défaut, de l'index de PyTorch, à la version exacte mais sans empreinte. Ils
    # s'installent sans ce qu'ils demandent : ce que torch demande est donc nommé ici (filelock, typing-extensions, setuptools,
    # sympy, networkx, jinja2, fsspec ; à relire quand la version de torch de whisperx.json change). WhisperX aussi s'installe
    # sans ce qu'il demande (ni pyannote, ni faster-whisper, ni triton) : l'alignement n'a besoin que de ce qui suit.
    'paquets-whisperx.txt': {'demandes': ['transformers', 'pandas', 'nltk', 'numpy>=2.1', 'filelock', 'typing-extensions>=4.10.0', 'setuptools', 'sympy>=1.13.3', 'networkx', 'jinja2', 'fsspec'],
                             'sans': [], 'seuls': ['whisperx==' + EPINGLE['whisperx']['version']], 'pythons': EPINGLE['torch']['pythons'],
                             'tete': 'Ce que caler_mots.py installe dans son environnement, à côté de torch et torchaudio.'},
}


def nom_de(paquet):
    """Le nom d'un paquet tel que les listes l'écrivent : « Typing_Extensions » et « typing.extensions » sont typing-extensions."""
    return re.sub(r'[-_.]+', '-', paquet).lower()


def milieux(python, machine):
    """Le Python et la machine visés, tels que les conditions des dépendances les nomment. À chaque version corrective de 0 à 99 :
    une condition sur python_full_version (« < "3.11.3" », « == "3.12.7" ») ne doit rien faire oublier. Et pour trois noyaux de
    Linux, un ancien, un courant, un lointain, pour une condition sur platform_release."""
    for noyau in ('6.8.0', '4.19.0', '9.9.0'):
        for corrective in range(100):
            yield {'python_version': python, 'python_full_version': f'{python}.{corrective}', 'implementation_version': f'{python}.{corrective}',
                   'platform_machine': machine, 'sys_platform': 'linux', 'platform_system': 'Linux', 'os_name': 'posix',
                   'implementation_name': 'cpython', 'platform_python_implementation': 'CPython', 'platform_release': noyau, 'platform_version': '#1 SMP'}
            if noyau != '6.8.0':
                break


def vaut(condition, python, machine, supplements):
    """Une condition vaut-elle pour ce Python et cette machine ? Sans supplément, ou avec l'un de ceux qu'on a demandés au paquet
    (pip ne regarde le cas sans supplément que si on n'en demande aucun : ici on en voit donc parfois un de trop, jamais un de
    moins). Une condition qui ne s'évalue pas compte pour vraie : mieux vaut un paquet de trop à regarder qu'un oubli."""
    if condition is None:
        return True
    for milieu in milieux(python, machine):
        for supplement in ['', *supplements]:
            try:
                if condition.evaluate({**milieu, 'extra': supplement}):
                    return True
            except Exception:
                return True
    return False


def oublies(demande_par, presents, python, machine):
    """Ce que les paquets retenus demandent pour ce Python et cette machine, et que la liste ne sert pas : un paquet absent
    (« nom (demandé par tel paquet : sa demande) »), une version retenue hors de ce qu'un paquet demande, un supplément demandé
    que pip n'a pas pris. demande_par : {paquet: (ses demandes, telles que son fichier les écrit, les suppléments qu'on lui a
    demandés)} ; presents : {paquet: version retenue}."""
    manque = []
    for paquet, (demandes, supplements) in sorted(demande_par.items()):
        for ecrit in demandes:
            try:
                d = Requirement(ecrit)
            except Exception:
                manque.append(f'une demande illisible de {paquet} ({ecrit[:80]})')
                continue
            if not vaut(d.marker, python, machine, supplements):
                continue
            nom = nom_de(d.name)
            if nom not in presents:
                manque.append(f'{nom} (demandé par {paquet} : {ecrit})')
                continue
            # la version retenue : pip ne l'a pas confrontée à cette demande s'il a lu la condition pour un autre Python
            if presents[nom] is not None and not d.specifier.contains(presents[nom], prereleases=True):
                manque.append(f'{nom} {presents[nom]} hors de ce que demande {paquet} ({ecrit})')
            pris = {nom_de(x) for x in demande_par.get(nom, ([], []))[1]}
            for supplement in sorted(nom_de(x) for x in d.extras):
                if supplement not in pris:
                    manque.append(f'{nom}[{supplement}] (demandé par {paquet} : {ecrit})')
    return manque


def resoudre(demandes, contraintes, avant, python, machine, seul=False):
    """Ce que pip retiendrait : {nom: version}, et ce que chaque paquet retenu demande : {nom: (demandes, suppléments)}."""
    with tempfile.TemporaryDirectory() as t:
        c = os.path.join(t, 'c.txt')
        open(c, 'w').write('\n'.join(contraintes) + '\n')
        r = subprocess.run([sys.executable, '-m', 'pip', 'install', '--dry-run', '--ignore-installed', '--quiet', '--disable-pip-version-check', '--report', os.path.join(t, 'r.json'),
                            '--uploaded-prior-to', avant, '--only-binary', ':all:', '--python-version', python, *[x for g in GLIBC for x in ('--platform', f'{g}_{machine}')], '--implementation', 'cp', '--target', os.path.join(t, 'x'),
                            '-c', c, *(['--no-deps'] if seul else []), *demandes], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'pip ne résout pas {demandes} pour Python {python} sur {machine} :\n{r.stderr[-1500:]}')
        retenus = json.load(open(os.path.join(t, 'r.json')))['install']
        return ({nom_de(i['metadata']['name']): i['metadata']['version'] for i in retenus},
                {nom_de(i['metadata']['name']): (i['metadata'].get('requires_dist') or [], i.get('requested_extras') or []) for i in retenus})


def parution(fichier):
    """Le moment où un fichier a paru sur pypi.org, en UTC ; None s'il ne se lit pas."""
    ecrit = str(fichier.get('upload_time_iso_8601') or fichier.get('upload_time') or '').strip().replace(' ', 'T')
    if ecrit.endswith(('Z', 'z')):
        ecrit = ecrit[:-1] + '+00:00'
    try:
        quand = datetime.datetime.fromisoformat(ecrit)
    except ValueError:
        return None
    if 'T' not in ecrit:
        return None                                   # une date sans heure : on ne sait pas si elle précède le délai
    return quand.astimezone(datetime.timezone.utc) if quand.tzinfo else quand.replace(tzinfo=datetime.timezone.utc)


def roues_gardees(fichiers, avant):
    """Les roues d'une version qui ont paru avant « avant », sans celles que leur auteur a retirées. Le délai vaut pour chaque
    fichier, pas pour la version : une roue ajoutée après coup à une version ancienne n'a pas attendu."""
    limite = parution({'upload_time_iso_8601': avant})
    return [f for f in fichiers if f.get('packagetype') == 'bdist_wheel' and not f.get('yanked') and parution(f) is not None and parution(f) < limite]


def empreintes(nom, version, avant):
    with urllib.request.urlopen(f'https://pypi.org/pypi/{nom}/{version}/json', timeout=60) as r:
        j = json.load(r)
    # les roues seulement, jamais l'archive de sources : pour la fabriquer, pip irait chercher ses outils de fabrication, qui
    # ne sont pas dans la liste et n'ont pas d'empreinte. setup.sh et caler_mots.py installent avec
    # --only-binary :all: : là où une roue manque, pip refuse au lieu de fabriquer.
    roues = roues_gardees(j['urls'], avant)
    if not roues:
        sys.exit(f'{nom} {version} n\'a aucune roue parue avant le {avant[:10]} sur pypi.org : il ne peut pas entrer dans une liste')
    return sorted({f['digests']['sha256'] for f in roues}), min(parution(f) for f in roues).strftime('%Y-%m-%d')


def condition(ou, partout):
    """La condition d'une ligne : rien si elle vaut pour tous les Python et toutes les machines de la liste."""
    if ou == partout:
        return ''
    tous = sorted({p for p, _ in partout})
    pythons = sorted({p for p, _ in ou}, key=lambda v: tuple(map(int, v.split('.'))))
    machines = sorted({m for _, m in ou})
    if ou != {(p, m) for p in pythons for m in machines}:
        sys.exit(f'une ligne ne vaut que pour {sorted(ou)} : cas non prévu, à écrire ici')
    bouts = []
    if len(pythons) < len(tous):
        bouts.append('(' + ' or '.join(f'python_version == "{p}"' for p in pythons) + ')' if len(pythons) > 1 else f'python_version == "{pythons[0]}"')
    if len(machines) < len(MACHINES):
        bouts.append(f'platform_machine == "{machines[0]}"')
    return ' ; ' + ' and '.join(bouts)


def liste(nom, reglage, avant):
    pythons = reglage.get('pythons', PYTHONS)
    partout = {(p, m) for p in pythons for m in MACHINES}
    retenus = {}
    for python, machine in sorted(partout):
        trouves, demande_par = resoudre(reglage['demandes'] + reglage.get('contraintes', []), reglage.get('contraintes', []), avant, python, machine)
        if reglage.get('seuls'):      # pris sans ce qu'ils demandent, exprès : leurs demandes ne sont pas relues
            trouves.update(resoudre(reglage['seuls'], [], avant, python, machine, seul=True)[0])
        manque = oublies(demande_par, trouves, python, machine)
        if manque:
            sys.exit(f'{nom} : pour Python {python} sur {machine}, il manque ' + ' ; '.join(manque) + '.\npip a lu ces conditions pour le Python '
                     f'qui le fait tourner ({sys.version_info.major}.{sys.version_info.minor}). Ajouter ces paquets, ces bornes ou ces suppléments aux demandes de la liste (LISTES), puis relancer.')
        for paquet, version in trouves.items():
            if paquet not in reglage['sans']:
                retenus.setdefault((paquet, version), set()).add((python, machine))
    lignes = [f'# {reglage["tete"]} Fait par outils/verrou.py le {datetime.date.today():%d/%m/%Y} : ne pas retoucher à la main.',
              f'# Versions publiées avant le {avant[:10]}, résolues pour Python {", ".join(pythons)} sur Linux (PC et ARM). Une ligne par paquet, puis',
              '# l\'empreinte de chacune de ses roues parues avant cette date sur pypi.org : pip refuse tout autre fichier (--require-hashes).']
    if reglage.get('modules'):     # lues par kit/paquets.py : ce que le kit demande, ce qui doit se charger, les autres noms d'un module
        lignes += ['# racines : ' + ' '.join(nom_de(Requirement(d).name) for d in reglage['demandes']), '# modules : ' + ' '.join(reglage['modules']),
                   '# autres noms : ' + ' '.join(f'{nom_de(r)}={",".join(nom_de(a) for a in autres)}' for r, autres in reglage.get('autres', {}).items())]
    for paquet, version in sorted(retenus):
        sommes, paru = empreintes(paquet, version, avant)
        ou = condition(retenus[(paquet, version)], partout)
        lignes.append(f'{paquet}=={version}{ou} \\')
        lignes += [f'    --hash=sha256:{s}' + (' \\' if n < len(sommes) - 1 else '') for n, s in enumerate(sommes)]
        print(f'  {paquet} {version}{ou} (paru le {paru}, {len(sommes)} fichiers)')
    return '\n'.join(lignes) + '\n'


def main():
    avant = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=DELAI_JOURS)).strftime('%Y-%m-%dT00:00:00Z')
    change = False
    for nom, reglage in LISTES.items():
        print(nom)
        texte = liste(nom, reglage, avant)
        chemin = os.path.join(KIT, nom)
        ancien = open(chemin, encoding='utf-8').read() if os.path.isfile(chemin) else ''
        # (tout compte, l'en-tête aussi, sauf ses deux dates : celle du jour et celle du délai)
        sans_date = lambda t: '\n'.join(re.sub(r'\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}', 'date', l) if l.startswith('#') else l for l in t.split('\n'))
        if sans_date(ancien) != sans_date(texte):
            change = True
            if '--voir' in sys.argv:
                print(f'  {nom} changerait')
            else:
                open(chemin, 'w', encoding='utf-8').write(texte)
                print(f'  {nom} écrit')
        else:
            print(f'  {nom} : rien ne change')
    return 2 if change and '--voir' in sys.argv else 0


if __name__ == '__main__':
    sys.exit(main())
