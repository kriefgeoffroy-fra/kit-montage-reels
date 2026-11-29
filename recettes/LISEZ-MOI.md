# Recettes de trucage

Chaque recette a servi une fois, sur un plan précis : ses chiffres (images, positions, durées) ne valent que pour ce plan. Pour une nouvelle vidéo, on reprend la technique et on règle les chiffres ; un agent sait le faire en lisant les scripts commentés.

Les scripts lisent et écrivent dans un dossier de travail : la variable TRAVAIL (par défaut le dossier courant). Ils supposent le kit et le dossier serie à côté (TRAVAIL/kit, TRAVAIL/serie), comme pour un épisode.

Règle commune : un trucage réaliste (un geste qui n'a pas eu lieu, un plan généré) se signale. Dans une vidéo publiée, il porte une étiquette "généré par IA" à l'image, ou le trucage se dévoile dans la vidéo elle-même, par exemple avec le vrai plan raté juste après.

## ballon-qui-rentre : corriger un tir dans un plan large

Le tireur rate, le ballon rentre quand même. On efface le vrai ballon avec une plaque faite des images voisines recalées, puis on le repose décalé de quelques dizaines de pixels : il arrive sur l'arrière de l'arceau, passe derrière l'arc avant et entre dans le filet, qui l'épouse puis se détend. Le cadre se resserre ensuite sur le panier dans le même plan.

- track.py suit la caméra (similitude par rapport à une image de référence, sur la zone du panier) et écrit T.json.
- ball.py lisse la trajectoire réelle du ballon (ball_raw.json, positions relevées image par image) et écrit ball_ref.json.
- matte.py et matte2.py font les plaques locales et le cache du ballon réel (différence avec la plaque, ellipse ajustée).
- vfx.py efface et repose le ballon, avec le filet qui réagit ; calib.json porte les repères de l'arceau, mesurés sur le plan.
- regen.py et regen4k.py sortent les images brutes du plan avec la même chaîne que serie/assemble.py ; zoom.py fait le cadre qui se resserre en reprenant le fond net de l'image 4K.
- poser_ouverture.py pose le tout dans le cache d'assemble.py, après un premier passage de celui-ci.
- teaser_tir.py fabrique le plan du teaser à partir du vrai tir, raté.

Ordre : regen.py, regen4k.py, track.py, ball.py, matte.py, matte2.py, vfx.py, zoom.py, puis l'arrêt sur image s'il y en a un, poser_ouverture.py et assemble.py relancé. Les fichiers de départ (F_all.npy, les images du plan ; ball_raw.json ; calib.json) se préparent à la main pour chaque plan : la recette les décrit, elle ne les fabrique pas.

## arret-sur-image : figer l'image, éclair, émoji

gel.py : le ballon est dans le filet, l'image se fige, un éclair blanc passe, un émoji arrive en rebond (autocollant avec liseré blanc et ombre douce), puis le cadre glisse pour laisser la place au titre. Tout part d'une seule image, donc rien ne bouge à part le cadre et l'émoji. gel2.py : arrêt sur image de la fin, sur un rire, avec éclair et cadre qui se resserre. Les images sortent en .npy et se posent avec `python3 serie/poser_images.py`.

Prendre l'image qui suit la dernière image du segment précédent, sur la même grille de temps, pour que le mouvement s'arrête sans saut.

## affiche-detouree : affiche plein écran

affiche.py : l'image se fige, le fond devient flou, couleur 1 à gauche d'une diagonale et couleur 2 à droite, les deux personnes restent nettes avec un liseré blanc, les noms en capitales Anton, la date et l'heure en pastilles. matte.py détoure les deux personnes (u2net passé sur l'image entière puis sur chaque moitié, pour plus de détail). Les retouches du détourage (une personne du fond collée à une épaule, un reflet du parquet) sont propres à l'image d'origine : à refaire à chaque fois.

## fin-musicale : un extrait de musique seul, après la chute

build_fin.py part du fichier final déjà validé. Le début et la fin sont recopiés sans réencodage ; seul le passage du milieu est refait : l'image figée continue de se resserrer sur le visage, passe en noir et blanc pendant que la pastille de la chute garde sa couleur, le noir gagne les bords, et l'extrait joue seul avant de s'éteindre sur le plan suivant. Le passage refait est encodé avec les mêmes réglages que l'original, entre deux images clés, pour que les en-têtes restent les mêmes. reperer.py trouve les mots chantés dans le mp3 (Parakeet) et l'énergie de la voix, pour caler la coupe. nals.py lit les paramètres d'encodage d'un fichier.

Le kit ne fournit aucune musique. Les droits du morceau restent l'affaire de celui qui publie.

Piège : le limiteur d'ffmpeg retarde le son de la durée de son attaque (5 ms) ; `latency=1` le compense.

## clip-ia-au-format : un plan généré, remis à la verticale

Les générateurs de vidéo sortent souvent un clip horizontal (ici 1280x720, 24 images par seconde). suivi.py détoure la personne image par image et écrit une boîte et un centre par image (clip/boites.json) ; recadrer.py en tire un cadre vertical qui suit la personne et garde l'objet de l'action (le panier), agrandit en 1080x1920, cale la vitesse et le son, et pose un éclair blanc sur la coupe. Le segment se pose comme un rush nommé clipia.

texte-modele.txt est un modèle de texte pour le générateur, avec l'image de départ : décrire l'action pas à pas, la vitesse réelle, la personne (coiffure, vêtements) pour qu'elle reste la même du début à la fin, personne d'autre dans le champ, les sons, ni musique ni texte.

Limites vues : le cadre vertical ne garde qu'une bande du clip horizontal, agrandie, donc moins nette que le reste ; le générateur peut ajouter des gens qu'on ne lui a pas demandés. Un plan généré se livre en variante, à côté de la version sans IA, avec l'étiquette "généré par IA" pendant tout le plan.
