#!/usr/bin/env python3
"""Les trois scènes de l'exemple, filmées dans une petite appli inventée (appli/index.html).

    python3 scenes.py [soif goutte jardin]       # dans travail/, à côté de ce script ; une minute en tout

À prendre pour modèle avec votre page : une fonction par scène, des gestes, et des repères pour y poser les bruitages.
"""
import os
import sys
from urllib.parse import urlencode

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from filmer import Tournage  # noqa: E402

KIT = os.path.normpath(os.path.join(ICI, '..', '..'))      # le dossier servi : l'appli prend ses polices dans serie/polices
APPLI = '/carrousel/exemple/appli/'
HEURE = '2027-05-12T08:30'                                 # l'heure que lit la page : le film est le même dans un an
RAPPEL = {'jour': 'dimanche 16 mai', 'heure': '09:00', 'titre': 'Mes plantes', 'texte': 'Le basilic a soif.'}


def soif(sortie):
    """L'accueil : le basilic pique du nez, et l'appli dit pourquoi."""
    with Tournage(KIT, sortie, heure=HEURE) as t:
        t.ouvrir(APPLI)
        t.passer(1)
        t.filmer(.8)
        t.marquer('soif')
        t.js('avoirSoif(true)')
        t.filmer(1.75)
        t.marquer('touche')
        t.toucher('#heros .rond')
        t.filmer(2.6)


def goutte(sortie):
    """Le doigt maintient la goutte, la plante se relève ; quatre jours plus tard, le rappel tombe sur l'écran verrouillé."""
    with Tournage(KIT, sortie, heure=HEURE) as t:
        t.ouvrir(APPLI)
        t.passer(.5)
        t.js('avoirSoif(true)')
        t.js('ouvrir()')
        t.passer(2.4)
        t.filmer(.55)
        t.marquer('appuie')
        t.toucher('#goutte', appui=1.5)
        t.marquer('arrose')
        t.filmer(1.75)
        t.ouvrir(APPLI + 'verrou.html?' + urlencode(RAPPEL))
        t.passer(1 / 30)
        t.marquer('verrou')
        t.filmer(.95)
        t.marquer('rappel')
        t.filmer(2.3)


def jardin(sortie):
    """L'ouverture de l'appli, puis les autres plantes sous le pouce."""
    with Tournage(KIT, sortie, heure=HEURE) as t:
        t.ouvrir(APPLI + '?ouverture')
        t.passer(.1)
        t.filmer(3)
        t.defiler(None, 345, .9)
        t.filmer(1.1)
        t.defiler(None, -345, .9, 'doux')
        t.filmer(.6)


SCENES = {'soif': soif, 'goutte': goutte, 'jardin': jardin}

if __name__ == '__main__':
    dossier = os.path.join(ICI, 'travail')
    os.makedirs(dossier, exist_ok=True)
    for nom in sys.argv[1:] or SCENES:
        if nom not in SCENES:
            raise SystemExit(__doc__)
        SCENES[nom](os.path.join(dossier, nom + '.mp4'))
