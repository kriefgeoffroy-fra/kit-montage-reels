# Calques animés (HyperFrames) : vagues, compteur, mot qui pope, sept effets, animations

HyperFrames (HeyGen, licence Apache 2.0) rend une vidéo à partir d'une page HTML, image par image, toujours à l'identique. Ce dossier s'en sert pour tous les calques animés d'une série d'épisodes (dossier serie) : l'ouverture et la signature de fin, avec deux vagues qui ondulent et un ballon en 3D qui rebondit dessus, et le compteur et le mot qui pope des épisodes. Il rend aussi sept effets et six animations à poser sur n'importe quelle vidéo verticale (sections Les sept effets et Les animations).

Le compteur et le mot qui pope ont d'abord été faits avec Remotion (dossier remotion). Ils sont portés ici à l'identique : mêmes réglages, mêmes fichiers d'épisode, mêmes images à quelques pixels de bord près. Un seul moteur suffit donc pour tous les calques, et celui-ci est sous licence libre, ce que Remotion n'est pas.

Versions épinglées dans package.json : hyperframes 0.9.106, gsap 3.13.0, three 0.159.0 et la police Caveat (@fontsource/caveat 5.3.1, OFL) des annotations écrites à la main. Il faut Node.js 22 ou plus récent, ffmpeg, et Chrome ou Chromium. preparer.sh coupe la télémétrie de HyperFrames.

## Ce qu'il y a

- `projet/ouverture.html` : l'ouverture, 1,9 s. Deux bandes de vagues montent du bas, l'étiquette au nom de la série claque, le nom du club monte avec la seconde vague, le ballon sort de l'eau, retombe sur la crête et la remonte en roulant, puis tout repart vers le bas. Elle remplace le titre d'ouverture de serie/charte.py et se pose au même instant que lui, sur le premier plan qui suit l'ouverture sur l'action.
- `projet/fin.html` : la signature de fin, 3,9 s. Les vagues, les instants et les textes de serie/fin.py (panneau blanc, nom, fonction, trois pastilles), mais les vagues ondulent et le ballon traverse le haut de l'image, rebondit sur la première vague, qui se creuse, puis retombe sur le bout droit de la pastille de l'appel ("Abonnez-vous") à 2,2 s et ricoche hors de l'image. La pastille s'enfonce et penche, puis saute, grossit, s'élargit pour montrer la suite de l'appel ("Abonnez-vous, à bientôt") et garde une ombre jusqu'à la fin. Le regard suit le ballon : il finit sur ce qu'on demande au spectateur. Sans ballon (`--sport aucun`), la pastille sursaute seule et garde son texte.
- La fermeture de la signature, c'est-à-dire la façon dont elle finit sur l'appel. `--fermeture rebond`, par défaut : celle du ballon. `--fermeture saut` : pour une vidéo dont le sport n'a pas de ballon. Pas de ballon ; à 2,2 s, la pastille se ramasse, saute, grossit et montre la suite de l'appel, comme sous le ballon. `poser.py --saut` garde le pop de ce saut. `--fermeture ceinture` : pour un sport de combat. Une ceinture nouée tombe du haut de l'image sur la pastille de l'appel, au même instant que le rebond, puis ricoche vers la droite ; la pastille réagit comme sous le ballon. Elle est noire par défaut, `--couleur-ceinture` en donne une autre. `poser.py --ceinture` pose le souffle de sa chute, le toc et le pop du contact. Une autre fermeture s'ajoute dans FERMETURES (rendre.py) et dans fin.html.
- `projet/assets/js/balles.js` : les ballons en 3D, avec des textures peintes au chargement : foot, tennis et tennis de table (`--sport ping` : balle orange, trois étoiles et "40+", sans marque). Un autre ballon s'ajoute dans PEINTRES (sa texture) et MATIERE (son rendu).
- `projet/compteur.html` : un nombre qui grimpe dans une pastille, un libellé dessous. Roues de compteur kilométrique avec retenue et flou de mouvement, valeur finale qui claque, éclat et reflet à l'arrivée. Un nombre tenu 0,3 s ou plus avant de rouler (un "5" qui attend de passer à "60") reste au milieu de la pastille, puis glisse à la place des unités en 0,2 s.
- `projet/pastille.html` : le mot qui pope de la série (pastille() de serie/charte.py), sur une ou plusieurs lignes. Un nombre dans le texte ("12 PAR ÉQUIPE") peut rouler jusqu'à sa valeur.
- `projet/assets/js/serie.js` : les calculs et le dessin de ces deux calques, repris des composants Remotion (Odometre, Eclat, Pilule, et le ressort de Remotion pour le claquement), avec les couleurs des chartes.
- `reglages.py` : les réglages d'un compteur ou d'une pastille, avec les mêmes options et les mêmes valeurs par défaut que remotion/outils/compteur.py et pastille.py. Un fichier de réglages fait pour l'un sert à l'autre.
- `rendre.py` : rend un calque en MOV ProRes 4444 transparent, en aperçu MP4 sur un fond d'essai, ou en suite d'images PNG.
- `poser.py` : pose les calques sur le montage avec leurs bruitages (whoosh, pops, un toc quand le ballon touche la vague, un toc et un pop quand il retombe sur la pastille), floute le plan sous la signature comme serie/fin.py, remet le son à -14 LUFS et nettoie le fichier. Il écrit à côté de la sortie le journal des bruitages (NOM.bruitages.json, en reprenant celui du montage), que lit outils/oreilles.py synchro. `--calque FICHIER@T`, répétable, pose un calque transparent de plus (un compteur, une pastille) dans le même encodage, sans bruitage. Sur un nouvel épisode, le compteur passe par là plutôt que par episode.py, qui réencode la vidéo une fois de plus. `--crf 19` ou `--crf 20` (18 par défaut) allège une vidéo de plus de 2 min 45, quand un outil de transfert limite la taille des fichiers. `--image FICHIER`, un fichier déjà posé : son image est reprise telle quelle et seul le son est refait (mêmes `--ouverture`, `--fin` et `--calque` que la première fois).
- `glitch.py` : le glitch, l'image qui saute (couches rouge et bleue décalées, bandes qui glissent, blocs aux couleurs de la signature, lignes de balayage), avec un petit son numérique fabriqué image par image, sans droits à régler. glitch() et son_glitch() s'appellent depuis un script de montage ; `python3 glitch.py calque entree.mov sortie.mov` glitche un calque transparent.
- `remplacer.py` : pour un épisode déjà monté, dont l'ancien titre et l'ancienne signature sont gravés dans l'image, refait les images qu'ils occupent avec les nouveaux calques posés sur un fond propre. Le son d'origine reste tel quel, avec ses bruitages ; seuls s'ajoutent ceux qui manquent (le toc du ballon).
- `refaire_fin.py` : pour un épisode déjà monté dont seule la signature change. Il la refait sans réencoder le reste : l'image repart de la dernière image clé avant la signature, le son ne change que sur les trames AAC qui reçoivent un bruitage, tout le reste est recopié octet pour octet. Il s'arrête si les en-têtes d'encodage de la fin diffèrent de ceux de la vidéo, et il contrôle lui-même les paquets, les horodatages, le décodage et le son.
- `episode.py` : rend les compteurs et les pastilles d'une vidéo et les pose dessus, avec leurs bruitages. Il lit le même fichier d'épisode que remotion/outils/episode.py (exemple : episodes/exemple.json).

## Mode d'emploi

```bash
bash hyperframes/preparer.sh            # une fois, avant le premier rendu
cd hyperframes
python3 rendre.py ouverture --club "Nom du club" --sport foot -o ouverture.mov
python3 rendre.py fin --sport foot -o fin.mov
python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2
# sport sans ballon : pas de ballon, la pastille de l'appel saute seule et montre la suite
python3 rendre.py ouverture --club "Nom du club" --sport aucun -o ouverture.mov
python3 rendre.py fin --fermeture saut -o fin.mov
python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2 --saut
# sport de combat : une ceinture nouée tombe sur la pastille de l'appel
python3 rendre.py fin --fermeture ceinture -o fin.mov
python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2 --ceinture
# un compteur en plus, dans le même encodage (son pop reste dans le plan de l'épisode)
python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2 --calque compteur.mov@22.4
```

Le nombre après @ est l'instant du montage, en secondes, où le calque démarre. Sur un processeur sans carte graphique, chaque calque se rend en moins d'une minute.

- Dans un nouveau montage, le plan de l'épisode n'a ni `C.titre` ni clé "fin" (ni leurs bruitages), et le plan large de fin reste nu : les deux calques se posent ensuite avec poser.py.
- `--info "SAMEDI À 15 H"` ajoute à l'ouverture une pastille sous les vagues, pour annoncer un match par exemple.
- Pour juger une proposition avant le montage : `python3 rendre.py fin --sport tennis --apercu -o apercu_fin.mp4`.
- Les textes de la signature (nom, fonction, site, compte, appel, suite de l'appel) sont des variables de fin.html : leurs valeurs par défaut sont en tête du fichier. Avec une suite vide, la pastille saute sans s'élargir.
- Épisode déjà monté : `python3 remplacer.py plan.json`, avec le format du plan en tête du script. Sous la signature, le fond est la dernière image propre, figée puis floutée comme serie/fin.py ; sous l'ouverture, des images préparées à part (fond.npy).
- Épisode déjà monté dont seule la signature change : `python3 refaire_fin.py video.mp4 sortie.mp4 --calque fin.mov --depart N`, où N est la première image de l'ancienne signature. À préférer à remplacer.py quand c'est possible, parce que le reste de l'épisode ne repasse pas dans l'encodeur.

Compteur et mot qui pope :

```bash
python3 reglages.py compteur c.json --etape 0:0:250:0.72 --libelle "LIBELLÉ" --couleur-nombre couleur_2 --couleur-libelle couleur_1 --duree 3
python3 rendre.py compteur --reglages c.json -o compteur.mov            # calque transparent, MOV ProRes 4444
python3 reglages.py pastille p.json --texte "12 PAR ÉQUIPE" --couleur couleur_2 --duree 1.45 --nombre 0:0:0:12:0.36
python3 rendre.py pastille --reglages p.json --apercu -o apercu.mp4     # aperçu sur fond d'essai
python3 episode.py episodes/exemple.json video.mp4 sortie.mp4           # tous les calques d'une vidéo, avec leurs bruitages
```

Le calque dure ce que disent ses réglages (`--duree`). `--images` sort un dossier d'images PNG transparentes au lieu du MOV, pour un contrôle image par image. Pour recouvrir un ancien compteur ou un ancien mot gravé dans une vidéo déjà montée : `--marge 8 --enveloppe 0.0334`, et `--depart-libelle` mesuré sur la vidéo (méthode et outil de repérage dans remotion/LISEZ-MOI.md). episode.py garde le son d'origine tel quel s'il n'y a rien à y ajouter, sinon il le réencode une seule fois (AAC 256 kb/s, sans substitution de bruit). Il ne touche pas à la sonie.

## Les sept effets

Sept effets courts de vidéo verticale, chacun dans sa page. effets.py les rend et les pose sur une vidéo à partir d'un plan JSON, avec leurs bruitages et le journal que lit outils/oreilles.py synchro.

| Effet | Où | Ce qu'il fait | Bruitages |
| --- | --- | --- | --- |
| Navigateur animé | projet/navigateur.html | Une fenêtre de navigateur monte en se redressant, l'adresse se tape lettre à lettre, la page charge (barre, squelette), défile, la souris clique et la caméra zoome sur le clic. | whoosh, clavier, clic |
| Téléphone 3D | projet/telephone.html | Un téléphone en 3D (cadre métal en épaisseur, îlot, boutons, reflet) monte en tournant avec une vidéo ou une image à l'écran, flotte, puis son écran grandit jusqu'au plein cadre. | whoosh à l'arrivée et au plein cadre |
| Titre en éclat de verre | projet/eclat.html | Un panneau de verre gravé du titre claque, se fend depuis le point d'impact et part en éclats vers la caméra (three.js, reflets d'un studio fabriqué en code) ; ou les éclats s'assemblent en titre. | whoosh, boom, verre |
| Orbite 3D | projet/orbite.html | Des pastilles tournent sur un anneau incliné autour de la tête et passent derrière elle (le calque de derrière est masqué par le détourage u2net) ; l'anneau suit la tête. | whoosh, pop, whoosh |
| Arrêt sur image annoté | projet/annotation.html et effets.py | L'image se fige en photo (bordure blanche, inclinée, fond flouté) ou simplement, avec un éclair d'obturateur, puis des traits au feutre : cercle, flèche, soulignement, croix, texte écrit à la main (Caveat). | obturateur, feutre, whoosh |
| Snap zoom + whoosh | effets.py | Une approche lente, puis un coup de zoom en trois images sur le visage, avec flou de mouvement, tremblement, couleurs décalées et éclair très brefs, puis le retour. | whoosh, boom |
| Conversation qui envahit l'écran | projet/conversation.html | Des bulles de messagerie s'empilent (points de saisie, coches qui se cochent, pièce jointe vidéo), la pile grossit, puis l'accent recouvre tout l'écran avec un mot final. | pops, whoosh, boom |
| Carte (en plus) | projet/carte.html | Une carte de textes pour un motion design : étiquette, gros titre mot à mot (les mots entre astérisques en accent), texte, pastilles, liens avec icône, numéro d'étape. | selon le plan |

```bash
bash hyperframes/preparer.sh                       # une fois, avant le premier rendu
python3 hyperframes/effets.py plan.json            # exemple complet : hyperframes/effets/exemple.json
python3 hyperframes/effets.py plan.json --apercu   # rendu rapide pour un essai
```

Le plan décrit la vidéo source et la liste des effets ; son format est en tête de effets.py. Les "t" sont des temps de la source. Un arrêt en mode "pause" fige l'image et coupe le son pendant sa durée : la vidéo s'allonge d'autant et la suite se décale toute seule. En mode "voix", l'image se fige et le son continue. Chaque page se rend aussi seule pour un aperçu : `npx hyperframes render -c eclat.html --variables '{"fond":"apercu"}'`, depuis le dossier projet.

Réglages, effet par effet :
- snapzoom : `t` est l'instant du coup de zoom (un claquement de doigts, un mot), `approche` 0,5 s, `tenue` 0,9 s, `zoom` 1,38, `retour` vrai, `centre` [x, y], sinon la tête.
- orbite : `mots`, `rayon` (sinon 1,75 fois la largeur de la tête), `inclinaison` 17°, `roulis` -8°, `vitesse` 1,25 radian par seconde, `suivre` vrai (l'anneau suit la tête), `centre`. Avec `carte` (une liste d'éléments, comme pour l'effet carte), l'anneau tourne autour d'un titre au lieu d'une tête : il ne suit rien, et la carte sort avec lui (`carte_sortie`, par défaut 0,45 s avant la fin).
- arret : `duree`, `style` photo ou simple, `mode` pause ou voix, `annotations` (type, x, y, rx, ry, x2, y2, texte, t, d, taille) en pixels de l'image d'origine : elles suivent la photo quand elle s'incline.
- navigateur : `url`, `titre_onglet`, `image` (capture haute de la page), `clic` [x, y] en pixels de la capture, `t_clic`, `vitesse` (lettres par seconde), `defilement` (pixels de la capture), `theme` clair ou sombre, `decor` flou, noir ou net (ce qu'on voit autour de la fenêtre), `echelle` (taille de la fenêtre, 1 par défaut) et `y` (son centre).
- telephone : `video` et `debut`, ou `image` ; `entree` bas, cote ou aucune ; `sortie` plein_ecran, bas ou aucune ; `echelle`, `y`, `decor`. Pour que la sortie en plein cadre raccorde, le téléphone joue la suite de la source (`video` : la source, `debut` : l'instant de l'effet).
- eclat : `titre` (une barre verticale va à la ligne), `sous_titre`, `mode` eclate, assemble ou assemble_eclate, `t_arrivee`, `t_impact`, `impact_x` et `impact_y` (de -1 à 1 sur le panneau), `y`.
- conversation : `messages` (de "moi" ou "lui", texte, t, coches, piece et duree pour une vidéo jointe), `nom`, `t_envahir` (-1 sans invasion), `mot_final`, `y_bas`, `taille`.
- carte : `elements`, chacun avec son `type` (kicker, titre, texte, pastilles, lien, numero ou etape), son `texte` (ou `textes` pour des pastilles), son instant `t` et sa hauteur `y` ; au besoin `x` (centre horizontal, 540 par défaut), `taille` (police, ou diamètre du numéro), `icone` code, etoile ou fleche pour un lien, `numero` pour une étape (une ligne de pas à pas : la pastille du numéro, puis le texte), `couleur`. Les mots d'un titre entre astérisques passent dans l'accent, un mot seul ou plusieurs (*ça se partage*) ; une ponctuation isolée ("fait ?") reste collée au mot d'avant. `t_sortie` : début de la sortie (-1 : la carte reste).
- Tous les effets : `gain_sons` multiplie tous les bruitages de l'effet (0,6 pour un effet plus discret).
- charte du plan : `c_fond`, `c_accent`, `c_texte`, `c_encre`, `police` (inter, ou poppins). Par défaut, les couleurs de kit/charte.json.

## Les animations

Six animations de plus, posées par effets.py dans le même plan que les sept effets. Chacune a sa page, tout y est fonction du temps, et ses couleurs viennent de la charte du plan. Leurs recettes viennent de deux dépôts sous licence MIT, réécrites pour HyperFrames sans rien en copier (LICENCES-TIERS.md, section Recettes des animations). Les courbes d'accélération sont celles de GSAP, déjà installé : `F.courbe("power2.out")` dans projet/assets/js/effets.js.

| Animation | Où | Ce qu'elle fait | Bruitages |
| --- | --- | --- | --- |
| Texte animé | projet/texte.html | Cinq façons d'amener un titre. `masque` : lettres, mots ou lignes montent de sous un masque. `remplissage` : le mot en contour, la couleur monte par le bas, un trait d'accent à son bord. `elastique` : les lettres s'étirent, celle du milieu le plus, puis se relâchent ; la ligne de base ne bouge pas. `decodage` : les caractères défilent puis se fixent de gauche à droite. `surlignage` : une boîte d'accent se déploie derrière les mots entre astérisques. | whoosh, pop, clavier ou feutre, selon le mode |
| Graphique animé | projet/graphique.html | Un panneau avec son titre, ses valeurs et sa source. `barres` qui poussent ; `courbe` qui se trace ; `barres_courbe` : les barres s'amincissent et deviennent la courbe qui passe par leurs sommets, la valeur mise en avant reçoit une pastille ; `avant_apres` : deux barres, une flèche de l'une à l'autre, l'écart s'il est fourni. | whoosh, pop |
| Chiffre ou logo en particules | projet/particules.html | 3 200 points dérivent comme un ciel de nuit, puis se rassemblent pour dessiner le chiffre ; il se remplit, un trait d'accent se trace dessous, le libellé arrive. Avec une image, les points prennent ses couleurs et dessinent le logo. | whoosh, pop, whoosh |
| Loupe de verre | projet/loupe.html | Un document (la capture d'un article, d'un courrier, d'un rapport) arrive en feuille et se floute ; une loupe de verre descend le long du texte et se pose sur la ligne qui compte, nette et un peu grossie. | whoosh, pop |
| Transition | projet/transition.html | Entre deux plans d'un montage déjà coupé : un `volet`, un `iris`, un `losange` ou des `stores` aux couleurs de la charte couvrent l'image, la coupe se fait dessous, puis le plan suivant se découvre. | whoosh |
| Avant/après | projet/compare.html et effets.py | Écran partagé : une image ou une vidéo à gauche, l'autre à droite, un séparateur à poignée qui glisse, une étiquette de chaque côté. | whoosh, whoosh |

```bash
bash hyperframes/preparer.sh                       # une fois, avant le premier rendu
python3 hyperframes/effets.py plan.json            # exemple complet : hyperframes/effets/exemple-animations.json
python3 hyperframes/effets.py plan.json --apercu   # rendu rapide pour un essai
```

Dans le plan, une animation s'écrit comme un effet : `{"type": "texte", "t": 12.4, "mode": "masque", "texte": "UN TITRE|QUI *CLAQUE*"}`. Sans `duree`, chacune prend la sienne (texte 2,6 s ; graphique 4 s ; particules 4 s ; loupe 3,6 s ; transition 0,7 s ; avant/après 4 s). Sans `t_sortie`, elle sort d'elle-même juste avant la fin ; -1 pour qu'elle reste jusqu'à la coupe. Un effet peut porter sa propre charte (`c_fond`, `c_accent`, `c_texte`, `c_encre`, `police`) : elle passe devant celle du plan, pour cet effet seulement. Cela vaut aussi pour les sept effets.

Réglages, animation par animation :
- texte : `texte` (une barre verticale va à la ligne, les mots entre astérisques passent dans l'accent), `mode`, `par` lettre, mot ou ligne (pour le masque), `sous_titre` (une deuxième ligne, plus petite), `taille` 150 (réduite seule si le texte dépasse `largeur`, 900), `x` 540, `y` 800, `cadence` (2 : deux fois plus lent), `jeu` lettres, chiffres ou binaire (pour le décodage ; un chiffre défile toujours parmi les chiffres), `ombre` non pour l'enlever.
- graphique : `donnees` (pour chaque valeur : `libelle`, `valeur` et, au besoin, `texte`, la valeur telle qu'elle doit s'écrire), `mode`, `titre` (les mots entre astérisques en accent), `source`, `accent` (le rang de la valeur mise en avant ; la dernière sans consigne), `etiquettes` toutes ou accent, `t_morph` (l'instant où les barres deviennent courbe), `ecart` (le texte de l'écart d'un avant/après, tel quel), `x` 455, `y` 820, `largeur` 790, `hauteur` 760.
- particules : `texte` (le chiffre, tel quel) ou `image` (un logo), `libelle`, `nombre` 3200, `taille` 440, `largeur` 900, `hauteur_logo` 560, `y` 760, `t_rassemble` 0,35, `d_rassemble` 1,15, `plein` non pour qu'il reste en points, `voile` 0,5 (le voile sombre derrière ; 0 sans voile).
- loupe : `image` (la capture du document), `zones` (une ou plusieurs lignes : `x`, `y`, `w`, `h` en pixels de l'image, et `t`, l'instant où la loupe s'y pose ; la dernière est celle qui compte) ou `zone` [x, y, w, h], `agrandissement` 1,16, `flou` 5, `largeur` 790, `hauteur` 1120 (un document plus haut est cadré sur la ligne), `x` 465, `y` 840, `decor` flou, noir ou net.
- transition : `t` est l'instant de la coupe ; `style` volet, iris, losange ou stores, `sens` droite, gauche, bas ou haut, `duree` 0,7, `cx` et `cy` (le centre de l'iris).
- compare : `avant` et `apres`, une image ou une vidéo chacune, ou "source" (la vidéo du montage, par défaut pour `apres`) ; `etiquette_avant`, `etiquette_apres` ; `fin` retour (le séparateur repart d'où il vient et la vidéo reprend sans saut), balayage (il traverse) ou milieu (il reste ; par défaut entre deux images à part) ; `milieu` 540, `t_fin`, `debut_avant` et `debut_apres` (début de lecture d'une vidéo), `y_etiquettes` 330, `y_poignee` 900.
- `decor` (flou, noir, net) vaut aussi pour le texte, le graphique et les particules.

Règles :
- Un chiffre s'écrit tel qu'il est donné. Le graphique n'arrondit rien et ne calcule rien, ni total, ni pourcentage, ni écart ; ses barres partent de zéro. Des chiffres d'essai se disent dans le titre ou la source ("chiffres d'exemple"). Un chiffre entendu dans une interview se vérifie à sa source avant de s'écrire en grand.
- Sur un Reel, l'interface recouvre le bas de l'image et sa droite. Le panneau du graphique et la feuille de la loupe tiennent donc, par défaut, entre x = 60 et x = 860, au-dessus de y = 1440, et les étiquettes d'un avant/après sont à y = 330. Pour une vidéo qui va ailleurs, `x: 540` les centre.
- Une animation se pose là où l'image ne montre que des personnes qui parlent : un chiffre, une liste, un document. Les enchaîner cache ce qui se passe à l'image. Sur un motion design, un seul gros effet, pour l'accroche.

Pièges vus en les construisant :
- Sous un masque, l'ombre d'un texte était coupée au bord du masque : elle est posée sur le bloc entier (un filtre), après le masque.
- Pendant le décodage, un caractère plus large que la lettre finale débordait sur ses voisines : il est resserré à la largeur de sa place.
- Un logo sans transparence (un JPEG sur fond uni) : les points ne se posent que sur ce qui s'écarte de la couleur du coin, et ce fond est retiré avant d'afficher le logo. Un logo posé sur une photo ne marche pas : le donner détouré, en PNG.
- Transition : l'image reste couverte de 0,05 s avant la coupe à 0,05 s après (trois images), sinon un arrondi d'une image laisse voir la coupe. Elle ne fige ni ne prolonge aucun plan : elle se pose sur un montage déjà coupé.
- Avant/après : la place du séparateur est calculée une seule fois, par effets.py, qui la passe à la page (`positions`). La découpe des deux images et le trait ne peuvent donc pas se décaler.
- Les polices et les images arrivent après la première image : chaque page attend qu'elles soient là avant de mesurer (taille du texte, points du chiffre, place de la loupe).
- Un aperçu sur un fond d'essai n'a ni voix ni musique. Seuls dans la piste, les bruitages seraient remontés d'une quinzaine de décibels par la mise à -14 LUFS : effets.py voit une source sans son, ou silencieuse, laisse les bruitages à leur niveau de mixage et le dit dans son journal.

## Vos couleurs

En tête de projet/ouverture.html et de projet/fin.html (`:root`) : les deux couleurs des vagues, l'encre des textes et la couleur de l'étiquette. Les valeurs livrées sont celles de serie/serie.json.

Pour le compteur et la pastille : en tête de projet/assets/js/serie.js (SERIE et PAROLE), sous les mêmes noms que remotion/src/charte.ts (couleur_1, couleur_2, etiquette, accent...). Un réglage peut aussi donner une couleur en hexadécimal.

Pour les sept effets et les animations : en tête de projet/assets/js/effets.js (CHARTE), dans la clé `charte` du plan, ou dans un effet pour lui seul.

## Pièges

- Sur un épisode déjà monté, le nouveau calque ne cache pas l'ancien habillage : l'ancien titre n'est pas au même endroit que la nouvelle ouverture, et le panneau blanc de la signature laisse voir 14 % de ce qu'il y a dessous. D'où le fond propre de remplacer.py, jamais l'ancien habillage sous le nouveau.
- Quand l'ancien titre est posé sur un plan qui bouge, aucune image propre de ce plan n'existe sous le titre. On refait le plan depuis son rush, avec la conversion et la table de couleur du montage (serie/assemble.py, serie/couleur.py), recalé image par image. Ne jamais figer le plan à la place : l'arrêt se voit. Si le rush manque, le demander.
- La signature dure 3,9 s. Si le plan de fin dure plus longtemps qu'elle, poser.py tient sa dernière image jusqu'à la fin du montage ; l'ouverture, elle, laisse la place à la suite.
- Les bruitages de l'ancien habillage restent dans le son : poser le nouveau calque au même instant que l'ancien, pour que ses pops tombent avec les nouveaux textes, et n'ajouter que ce qui manque.
- Le son se réencode le moins possible : chaque passage en AAC 192 kb/s avec les réglages par défaut de ffmpeg (substitution de bruit, stéréo d'intensité) remplace une partie des aigus par du souffle, et après trois retouches d'un même épisode un son d'ambiance chargé prend un fond bruyant. Les scripts encodent en AAC 256 kb/s avec `-aac_pns 0 -aac_is 0` ; pour une retouche de plus, repartir du son de la version la plus ancienne qui reste.
- toc-1.wav contient deux coups : le premier à 0,128 s du début du fichier, un second plus faible à 0,33 s. Posé tel quel à l'instant du contact, le toc s'entend quatre images trop tard. poser.py avance donc le fichier de 0,128 s et le coupe à 0,30 s ; dans un plan de remplacer.py, un quatrième nombre fait la coupe (`["toc-1.wav", 2.072, 0.5, 0.30]` pour un coup à 2,2 s).
- Un effet qui doit tomber sur une image précise (le contact du ballon à 2,2 s, la 66e image) part 5 ms plus tôt dans la ligne de temps : le temps d'une image peut arriver un cheveu avant sa valeur ronde.
- Le point de chute du ballon se lit dans la page (place et taille de la pastille `#p3`) : si vous déplacez la signature, il suit la pastille. Le départ du ballon (`Y0` dans `trajet`) se déplace avec les vagues.
- La signature est remontée de 120 px pour rester dans la zone utile d'Instagram (rien d'important sous y = 1440) : `REMONTEE` dans fin.html déplace les vagues et le départ du ballon, et la feuille de style place le nom, l'activité et les pastilles (826, 944, 1041, 1157, 1272). Cotes : ../serie/LISEZ-MOI.md, "Zone utile d'Instagram".
- La largeur de la suite de l'appel se mesure dans la page au moment du contact, quand les polices sont chargées. Ne pas la lire au chargement.
- Pour raccorder une fin refaite (refaire_fin.py), ses en-têtes SPS et PPS doivent être ceux de la vidéo, à l'octet près. C'est le cas d'un encodage x264 fait avec les mêmes options de couleur, quel que soit le préréglage ou le CRF. Le raccord se fait avec `-auto_convert 0`, sinon ffmpeg réécrit les en-têtes dans chaque image clé et les paquets ne sont plus ceux d'origine.
- Tout ce qui bouge dépend du temps, c'est la règle de HyperFrames : pas de hasard sans graine fixe, pas de minuterie. Les vagues et le ballon se dessinent dans l'événement hf-seek, les textes suivent la ligne de temps GSAP. Le compteur et la pastille se redessinent en entier à chaque image, dans hf-seek, à partir du numéro de l'image, comme dans Remotion.
- HyperFrames n'accepte que des variables simples (texte, nombre, booléen, liste de choix, couleur). Les réglages d'un compteur ou d'une pastille passent donc en une seule variable texte, `reglages`, qui contient le JSON de reglages.py.
- HyperFrames lit la durée dans la page (data-duration). Pour le compteur et la pastille, rendre.py écrit une copie de la page à la durée des réglages (projet/rendu-*.html), effacée après le rendu.
- Le MOV est en bt709 : posé tel quel, il donne les mêmes couleurs que des images PNG converties en bt709.
- Le rendu se passe d'Internet : gsap et three viennent de npm et sont copiés dans projet/assets/lib, les polices viennent de serie/polices (Poppins et Anton, OFL). Si HyperFrames ne télécharge pas son Chrome, preparer.sh et rendre.py prennent celui du système (variable PUPPETEER_EXECUTABLE_PATH).
- Le rendu dans le nuage (HyperFrames Pro, avec un compte HeyGen) est payant : le kit rend tout sur la machine.
- Un rendu HyperFrames lancé en arrière-plan par un script peut s'arrêter ("render_cancelled_parent_exited") quand le terminal qui l'a lancé se ferme : effets.py le lance détaché (`HYPERFRAMES_RENDER_DETACHED=1`, entrée fermée, session à part).
- Avec `--strict-variables`, une variable que la page ne déclare pas arrête le rendu : effets.py ne passe à chaque page que celles qu'elle déclare.
- Une image entièrement opaque (le téléphone en plein cadre, l'écran envahi) sort en PNG sans canal alpha : elle se pose comme opaque.
- Sans les modèles de visage d'OpenCV, la tête se trouve par le haut du détourage u2net (la plus grande silhouette).
- Les calques rendus se gardent dans ~/.cache/kit-effets : même page, mêmes variables, même durée, et le calque est repris sans nouveau rendu.
- Si l'agent ne peut pas ouvrir un site dans un navigateur, la capture d'une page pour le navigateur animé se fabrique en local, par exemple à partir d'un README rendu en HTML puis photographié avec Playwright.
- Une adresse longue (github.com/compte/depot) dépasse la largeur de l'image à la taille par défaut d'un lien : `taille` 31 la garde sur une ligne.
- Le titre en éclat de verre couvrait la voix : ses bruitages ont été baissés d'environ 6 dB (arrivée : whoosh 0,2 et boom 0,08 ; impact : verre 0,7 et boom 0,12).
- Les gains des bruitages des effets ont été réglés avec outils/oreilles.py synchro : aux gains d'un pop, le verre, le clic et le clavier se perdaient sous la voix.
