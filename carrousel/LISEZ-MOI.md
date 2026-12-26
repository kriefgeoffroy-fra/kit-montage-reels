# Pages de carrousel : texte fixe, téléphone vivant

Une page de carrousel en aplat de couleur : un gros texte à gauche, qui ne bouge pas, et à droite un téléphone un peu penché dont l'écran est une vidéo. On y montre une appli qu'on touche, un site qui défile ou quelqu'un qui parle.

La page entière est une vidéo. Le décor et le texte sont photographiés une seule fois, puis seuls les pixels de l'écran changent d'une image à l'autre : le texte reste immobile et net.

![Les trois pages de l'exemple](exemple/planche.png)

## Ce qu'il faut

- ffmpeg, et Python avec numpy, opencv-python-headless et pillow (`bash kit/setup.sh` les installe).
- Playwright et son Chrome sans écran, qui photographient la page : `pip install playwright`, puis `python3 -m playwright install chromium`. Essayé avec Playwright 1.63, sous Linux.
- filmer.py pilote Chrome image par image. Il a été essayé sous Linux seulement, et sur un Mac ce pilotage n'existe pas, d'après les développeurs de Chrome. Un enregistrement d'écran le remplace (plus bas).

## Mode d'emploi

```bash
cd carrousel
python3 exemple/scenes.py                               # filme la petite appli de l'exemple, une minute : exemple/travail/*.mp4
python3 carrousel.py exemple/plan.json travail --essai  # une photo par page, en quelques secondes : travail/planche-essai.jpg
python3 carrousel.py exemple/plan.json travail          # page-1.mp4, page-2.mp4, page-3.mp4, planche.jpg et film.mp4
```

- `carrousel.py` : le plan (JSON) donne les pages. Son format est en tête du script. Trois pages de six secondes se rendent en une minute sur deux cœurs, film compris.
- `page.html` : la mise en page. Le texte, le téléphone et sa barre d'état y sont dessinés, sans image.
- `filmer.py` : filme une page web, une appli ou une maquette image par image, l'horloge du navigateur tenue. Pas une saccade, et deux passages donnent la même vidéo à l'œil. Les gestes : toucher, maintenir, défiler. L'heure que lit la page se choisit.
- `exemple` : une petite appli inventée (`appli/index.html`), ses trois scènes (`scenes.py`, à prendre pour modèle) et le plan.
- `film.mp4` : les pages qui défilent, en un seul fichier, pour les montrer avant de publier ou pour un réseau sans carrousel.

## Ce qui entre dans le téléphone

N'importe quelle vidéo, ou une image fixe (`"image"` à la place de `"video"`).

- Une page web ou une appli filmée par filmer.py : l'heure, le réseau et la batterie ne sont pas filmés, `"heure": "08:30"` les dessine.
- Un enregistrement d'écran de votre téléphone : il a déjà sa barre d'état, donc pas de clé `heure`. `"forme"` donne la largeur de l'écran divisée par sa hauteur (0,46 par défaut), et `"ile": false` retire l'îlot dessiné en haut.
- Quelqu'un qui parle : `"son": true` garde sa voix et la remet à -14 LUFS, `"boucle": "coupe"` évite de fondre la fin sur le début. L'écran est plus étroit qu'une vidéo verticale : `"zoom": 1.5` et `"cadrage": [0.5, 0.3]` amènent le visage au milieu.
- Une vidéo de téléphone en HDR passe d'abord par `python3 kit/sdr.py`, comme pour un montage.

## Vos couleurs

- `"charte": "serie"`, par défaut : les couleurs et le nom de `serie/serie.json`, en Poppins. `"charte": "parole"` : les couleurs de `kit/charte.json`, en Inter Display (posée par `kit/setup.sh`).
- La clé `identite` du plan change la police (une police installée sur la machine), le fond, l'encre, l'accent, le nom ou le logo pour tout le carrousel. Les mêmes clés dans une page (sauf la police) ne valent que pour elle.

## Ce qui fait une bonne page

- Une idée par page, en une dizaine de mots. Ce que dit le texte se passe à l'écran.
- La page 1 porte l'accroche : une vraie question ou une vraie phrase, en très grand. Sa première image sert de vignette dans la grille du profil, donc le téléphone doit déjà montrer quelque chose.
- Une citation est mot pour mot celle de la personne, sur l'extrait où elle la dit. Partir de la vidéo sans habillage : des sous-titres seraient coupés par le bord de l'écran.
- Cinq à neuf secondes par page. La vidéo tourne en boucle : `fondu`, par défaut, ramène à la première image sans raccord visible.
- Le téléphone sort un peu par le bas. Pour montrer un bouton du bas de l'appli, le remonter avec `haut`.
- Un fond par page et une vague qui court de l'une à l'autre (`"vague": true`) donnent envie de faire défiler. Pour un sujet grave, un seul fond, sans vague.
- Peu de sons, là où il se passe quelque chose à l'écran. La page boucle : un son se répète.

Le script écrit "À REVOIR" quand un texte touche le téléphone, sort des marges, est trop petit ou trop pâle. Sur la vidéo finie, il contrôle que rien ne bouge hors du téléphone et que la couleur du fond est la bonne. Les bruitages d'une page se contrôlent comme ceux d'un montage : `python3 outils/oreilles.py synchro page-2.mp4`. Sur une page sans voix, sa remarque "À écouter" ne compte pas.

## Publier sur Instagram

- Les pages font 1080 x 1350 (4:5), en H.264, à 30 images par seconde.
- Par l'API d'Instagram : dix éléments au plus, images, vidéos ou les deux. Chaque vidéo a son conteneur, avec `media_type=VIDEO`, `video_url` et `is_carousel_item=true`, puis un conteneur `CAROUSEL` les réunit. Un reel n'y entre pas (documentation de Meta, page "Content Publishing", lue en décembre 2026).
- Quand plusieurs pages ont le même fond, les mettre toutes en vidéo : une image et une vidéo ne passent pas par le même traitement, et la couleur peut changer un peu de l'une à l'autre.

## Pièges

- Chrome ne filme en pleine définition que si la densité lui est donnée au lancement (`--force-device-scale-factor`). Imitée par la page, elle donne des photos en densité 1.
- Un évènement tactile envoyé par le navigateur attend une image pour rendre la main, et tout se bloque : filmer.py fabrique les siens dans la page.
- Un défilement à crans (`scroll-snap`) ramène à la carte voisine pendant qu'on filme : `defiler` coupe ces crans sur la zone filmée.
- La barre d'état suit l'histoire. Un écran verrouillé n'affiche pas l'heure en haut : `"heure": [[0, "08:30"], [3.93, ""]]`.
- Lire les pages rendues avec OpenCV les assombrit d'un à trois niveaux sur 255. Le film les relit avec ffmpeg, avec les options données dans serie/LISEZ-MOI.md (Pièges).
