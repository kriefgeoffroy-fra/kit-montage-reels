# Calques animés avec Remotion

Remotion fabrique des vidéos en code (React) : chaque animation est écrite, donc réglable au pixel près et réutilisable d'une vidéo à l'autre. Il sert ici à ce que les sous-titres ASS du kit font mal : compteurs qui roulent, mots qui claquent, éclats, reflets.

Le montage reste celui du kit (ffmpeg et Python) : Remotion rend des calques transparents, poser.py les pose sur la vidéo aux bons instants, avec leurs bruitages.

## Remplacé par HyperFrames pour le compteur et la pastille

Le compteur (CompteurSerie) et le mot qui pope (PastilleSerie) existent aussi dans le dossier hyperframes, portés à l'identique : mêmes réglages, mêmes fichiers d'épisode, mêmes images à quelques pixels de bord près (compteur.html, pastille.html, reglages.py, episode.py). HyperFrames est sous licence libre et rend déjà l'ouverture et la signature : pour un nouveau montage, il suffit. Ce dossier reste pour les vidéos qui ont déjà des calques Remotion.

## La licence de Remotion

Remotion n'est pas sous licence libre. Il est gratuit pour un particulier, même en usage commercial, et pour une structure de trois personnes au plus ; une entreprise plus grande a besoin d'une licence payante, et les organismes publics comme les établissements d'enseignement ont besoin d'un accord écrit de Remotion. Voir remotion.dev/docs/license avant de vous en servir. La licence change avec la version 5.0 : la relire avant toute montée de version.

Remotion écrit "Made with Remotion" dans les métadonnées de ce qu'il rend : rendre.py et poser.py les retirent.

## Préparer

    bash outils/preparer.sh

npm ci (versions verrouillées par package-lock.json), copie des polices de la série (../serie/polices) dans public/polices, contrôle du navigateur. Si Remotion ne peut pas télécharger son navigateur, le rendu passe par le Chrome du système (google-chrome ou chromium).

Les consignes officielles de Remotion pour les agents ne sont pas copiées ici : les installer depuis leur source (`npx skills add remotion-dev/skills`, voir remotion.dev/docs/ai/skills) avant d'écrire une nouvelle composition.

## Les compositions (src/compositions)

- CompteurSerie : un nombre qui grimpe dans une pastille, un libellé dessous, à la géométrie des pastilles de la série. Roues de compteur kilométrique avec flou de mouvement, valeur finale qui claque, éclat et reflet à l'arrivée. Réglages : outils/compteur.py.
- PastilleSerie : le mot qui pope de la série (pastille() de serie/charte.py), sur une ou plusieurs lignes ; un nombre dans le texte ("12 PAR GROUPE") peut rouler. Réglages : outils/pastille.py.
- EssaiSelfie : une démonstration à la charte des prises de parole (titre qui rebondit, lettres une à une, compteur dans un anneau). Sert d'essai de rendu : `npm run essai`.

Les composants (src/composants) se reprennent pour de nouvelles compositions : Odometre (roues), Eclat, Pilule (pastille avec reflet), anim.ts (pop de la charte, courbes). Les couleurs sont dans src/charte.ts.

## Rendre et poser

Un calque seul :

    python3 outils/compteur.py out/c.json --etape 0:0:250:0.8 --libelle "LIBELLÉ" --couleur-nombre couleur_2 --couleur-libelle couleur_1 --duree 3
    python3 outils/rendre.py CompteurSerie out/c --props out/c.json        # dossier d'images PNG transparentes
    python3 outils/rendre.py EssaiSelfie out/essai.mp4 --opaque              # ou une vidéo opaque

Plusieurs calques sur une vidéo, avec leurs bruitages : un fichier d'épisode (modèle dans episodes/exemple.json) et

    python3 outils/episode.py episodes/exemple.json VIDEO SORTIE.mp4 [VIDEO2 SORTIE2.mp4]

poser.py convertit les calques avec la matrice bt709 (sans cela, ffmpeg prend bt601 et les couleurs se décalent), garde le son d'origine s'il n'y a rien à y ajouter, sort au format du kit (H.264 CRF 18, AAC 192k) et retire métadonnées et signature de x264. Un calque de 3 secondes se rend en une vingtaine de secondes.

## Refaire un élément déjà gravé dans une vidéo montée

Quand les rushs ne sont plus là, le nouvel élément recouvre l'ancien à chaque image.

1. Repérer l'ancien élément image par image (outils/reperer.py) : première image, changement de valeur, dernière image.
2. Même centre, même angle et même pop que l'ancien, avec `marge` (8 px de plus de chaque côté) et `enveloppe` (une image, 0.0334) : le pop prend sa plus grande valeur sur la durée d'une image, l'ancien ne dépasse donc jamais.
3. Le calque commence à la première image de l'ancien et reste plein jusqu'à une image après sa disparition, puis sort en 0,2 s. Vérifier qu'aucune coupe ne tombe dans la sortie.
4. Contrôler sur une planche (début, arrivée, fin) avant le rendu complet : aucun bord de l'ancien ne doit dépasser.

Les bruitages de l'ancien élément sont déjà dans le son : caler l'arrivée du nouveau sur la même image.

## Pièges

- Sans tsconfig.json, la commande remotion refuse de démarrer (remotion.config.ts en dépend).
- Un nombre à roues doit gérer la retenue : une roue supérieure n'avance que quand celle d'en dessous passe de 9 à 0.
- `setpts` du calque est avancé d'une demi-milliseconde dans poser.py : sinon la première image du calque peut tomber une image trop tard.
- rendre.py ouvre une page par cœur, et EssaiSelfie ne sort alors pas deux fois pareil : d'un passage à l'autre, dans la même version, quelques images changent d'un rien, et l'une d'elles peut perdre un morceau du compteur (vu en 4.0.547 comme en 4.0.550). Avec une page à la fois (`npx remotion render ... --concurrency=1`), les 150 images sont identiques. Pour comparer deux versions de Remotion, rendre avec une seule page.
