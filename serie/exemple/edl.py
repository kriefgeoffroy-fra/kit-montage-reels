"""Exemple d'épisode : la liste de montage. Segments son et image (SEGS), plans de coupe posés par-dessus (BROLL), nappe
d'ambiance (BED, aucune par défaut). Un rush se désigne par l'heure de son nom de fichier (voir rushs.py) :
"120000" pour 20260101_120000.mp4. Les temps a et b sont ceux du rush source, en secondes."""
FPS = 30
L = "120000"   # grand rush : l'interview
SEGS = [
    dict(id="hook",  clip="120500", a=4.00, b=7.60),                                    # ouverture : le geste le plus fort des rushs
    dict(id="title", clip="120800", a=20.00, b=23.30, kind="nat", gain=3.0),             # plan large sous le titre d'ouverture
    dict(id="intro", clip=L, a=30.00, b=44.80),                                          # le geste en cours va au bout, puis la phrase d'ouverture
    dict(id="rep1",  clip=L, a=60.00, b=65.50),
    dict(id="rep2",  clip=L, a=70.00, b=81.40, v=dict(z=1.15, cx=0.5, cy=0.15)),        # v : zoom et centre du cadre
    dict(id="suite1", clip=L, a=120.00, b=125.30),
    dict(id="suite2", clip=L, a=130.00, b=141.80),
    dict(id="fin",   clip="121500", a=10.00, b=14.20, kind="nat", gain=-5.0, fadeout=1.6),   # plan de fin sous la signature
]
BROLL = [
    dict(id="b_rep", over="rep2", at_src=75.10, dur=0, until=("rep2", 79.80), clip="120900", a=0.50, nat=-33),
    dict(id="b_suite", over="suite1", at_src=122.40, dur=4.5, clip="121500", a=6.00, nat=-33),
]
# Une nappe s'entend vite comme une ventilation : seulement si un micro coupe vraiment le son entre les phrases (LISEZ-MOI, "Souffle").
# BED = dict(clip="121500", a=1.0, b=30.0, level=-50.0, **{"from": "intro", "to": "suite2"})
BED = None
