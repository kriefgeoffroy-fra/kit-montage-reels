"""Teaser de l'exemple : trois plans d'action d'une seconde et demie pris dans les rushs, puis un plan large qui porte le
carton de fin. Accroche et carton de fin : serie.json (section « teaser »), ou ACCROCHE ici."""
SORTIE = "Teaser_exemple"
PLANS = [
    dict(clip="120500", a=4.00, dur=1.5),
    dict(clip="120800", a=21.00, dur=1.5, v=dict(z=1.10, cx=0.5, cy=0.40)),
    dict(clip="120900", a=1.00, dur=1.5, vitesse=0.5),      # ralenti : les rushs sont à 60 images par seconde
    dict(clip="121500", a=6.00, dur=3.4),                  # plan large : il continue, se floute, porte le carton de fin
]
