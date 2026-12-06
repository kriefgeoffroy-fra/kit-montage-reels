"""Sous-titres de l'exemple : texte relu de chaque segment de edl.py, lu par aligner.py.
Un mot peut porter une ancre « mot@42.5 » (temps du rush source du segment) qui fixe son début : à utiliser quand la
transcription a raté ou mal placé un mot (nom propre, mot noyé dans un bruit). Les segments absents ne sont pas sous-titrés."""

TEXTE = {
    "hook": "Le texte exact de l'ouverture.",
    "intro": "Le texte relu du segment, mot pour mot, avec sa ponctuation. Un mot mal placé reçoit une ancre@36.4 dans le temps du rush.",
    "rep1": "Chaque segment de edl.py a son texte ici,",
    "rep2": "et la phrase continue d'un segment à l'autre.",
    "suite1": "Une énumération se met aussi en liste à l'écran,",
    "suite2": "dans plan.py, ligne par ligne.",
}
