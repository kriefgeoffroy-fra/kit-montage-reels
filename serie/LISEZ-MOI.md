# Série d'épisodes

Les scripts qui montent un épisode à partir de plusieurs rushs filmés au téléphone (une interview, des plans de coupe, de l'ambiance), avec une charte commune à tous les épisodes : titre d'ouverture, cartons de nom, pastilles aux deux couleurs de la série, textes qui passent derrière les têtes, chapitres, listes, signature de fin, miniature, teaser et story de jour de match.

Ils s'appuient sur le dossier kit (vidlib.py, captions.py, segment.py) et sur les modèles téléchargés par `bash kit/setup.sh ~/models --whisper`.

## Mettre la série à vos couleurs

serie.json donne le nom de la série, ses six couleurs, la signature de fin (nom, activité, trois pastilles : site, compte, abonnement) et les textes du teaser. charte.py, fin.py, miniature.py et teaser.py le lisent ; une autre série peut avoir son propre fichier, désigné par la variable SERIE_CHARTE. Les polices (Poppins et Anton, licence OFL) sont dans polices.

## Mise en place

```
export RUSHS=/chemin/des/rushs TRAVAIL=$PWD
```

RUSHS est le dossier des rushs (par défaut le sous-dossier rushs du dossier courant), TRAVAIL celui où les outils rangent ce qu'ils en tirent : c<rush>/ (son, pauses, images clés), pieces/ (morceaux d'image déjà convertis, réutilisés d'un rendu à l'autre), look/ (planches).

## Les rushs

Un rush se désigne par l'heure de son nom de fichier : 120000 pour 20260101_120000.mp4. Beaucoup de téléphones filment en 4K, 60 images par seconde, HEVC 10 bits en HDR (HLG) : les scripts convertissent en SDR, 1080x1920, 30 images par seconde.

Si un outil de transfert refuse les gros fichiers, decouper-rushs.ps1 les copie sans réencodage en morceaux de 410 000 000 octets dans un sous-dossier morceaux, puis écrit morceaux\FINI.txt. Sous Windows, il suffit de poser "Decouper les gros rushs.bat" et le .ps1 dans le dossier des rushs et de double-cliquer sur le .bat. Les morceaux se relisent sans être recollés. Les rushs peuvent rester dans un sous-dossier (un par tournage, par exemple) : le .bat cherche aussi dans les sous-dossiers, sauf morceaux et Exports (les vidéos finies). Il se relance à chaque nouvel envoi : un rush déjà découpé (tous ses morceaux là, de la bonne taille au total, plus récents que lui) est sauté, et FINI.txt s'efface au début de chaque passage. Garder tous les rushs jusqu'à la version finale : chaque retouche repart alors des rushs.

## Monter un épisode

1. Regarder et écouter. `python3 serie/rushs.py` liste les rushs trouvés. Pour chacun : `python3 serie/prep.py RUSH` (son, images clés, planches dans look), `python3 serie/sil.py RUSH` (pauses), puis kit/transcribe.py sur c<rush>/audio16k.wav. `python3 serie/tw.py RUSH t0 t1` retranscrit finement une fenêtre, `python3 serie/kfsheet.py RUSH t0 t1 sortie.png` montre les images d'une plage.
2. Monter. Copier exemple dans un dossier d'épisode (ep) et réécrire ep/edl.py : les segments de son dans l'ordre du film (rush, début, fin, recadrage éventuel), les plans de coupe posés dessus (BROLL). Pas de nappe d'ambiance sous l'interview (`BED = None`), sauf si un micro coupe vraiment le son entre les phrases (plus bas, "Souffle sous toute l'interview"). `python3 serie/cuts.py RUSH t0 t1` donne le profil d'énergie du son pour couper dans un creux. Puis `python3 serie/assemble.py ep/edl.py` : ep/source_edit.mov et ep/timemap.json. `--dry` affiche la chronologie sans rien calculer. Un cadre qui avance : `v=dict(z=1.4, z1=1.55, cx=.5, cy=.4)`, de z à z1 sur la durée du plan ; compter environ dix fois la durée du plan en calcul.
3. Sous-titrer. `python3 serie/transcrire.py ep` (avec en second argument le dossier d'une version précédente, seuls les segments nouveaux sont retranscrits), relire ep/transcript_edit.txt, écrire ep/sous_titres.py (le texte exact de chaque segment), puis `python3 serie/aligner.py ep`. Les mots se calent ensuite sur la voix avec WhisperX, sur le texte relu et segment par segment : `python3 kit/caler_mots.py ep/base16k.wav ep/words.json ep/words_cale.json --montage ep/timemap.json`, puis, si le rapport est bon, `cp ep/words_cale.json ep/words.json` (README, "Caler les mots"). Dès que les mots sont calés, `python3 serie/fond.py ep` mesure le bruit de fond sous les paroles : 30 dB d'écart avec la voix au moins, dans chaque segment.
4. Habiller. Réécrire ep/plan.py : cartons de nom, mots qui popent, textes derrière les têtes, chapitres, liste, signature de fin. `python3 ep/plan.py` écrit ep/textes.txt, la liste des textes incrustés, à relire comme ep/caption_text.txt.
5. Rendre. `python3 serie/build_serie.py ep/plan.py behind` calcule les textes derrière les têtes et la signature de fin (le plus long, à lancer tôt). `... ass` écrit l'habillage, et `python3 serie/apercu.py ep "t1,t2,..." apercu.jpg` montre des images de l'épisode habillé sans tout rendre. `... all` fait le rendu, environ 1,1 fois la durée de l'épisode. `python3 serie/planche.py ep/FICHIER.mp4 "t1,t2,..." planche.jpg` contrôle le fichier final. Le rendu écrit à côté du fichier son journal des bruitages (NOM.bruitages.json), que mixage.py et hyperframes/poser.py reprennent : `python3 outils/oreilles.py synchro ep/FICHIER.mp4` contrôle, sur le fichier final, que chaque son tombe à moins de 40 ms de son instant (README, "Les oreilles du kit").
6. Miniature. Un fichier de textes comme exemple/miniature.json, puis `python3 serie/miniature.py ep/miniature.json RUSH@secondes Miniature` : versions 9:16 et 4:5, image prise dans le rush et convertie en SDR (un fichier image marche aussi). Choisir un moment vivant.
7. Teaser. Écrire ep/teaser.py sur le modèle de exemple/teaser.py, puis `python3 serie/teaser.py ep/teaser.py` : le fichier du teaser et ep/teaser/planche.jpg pour le contrôler. Les textes incrustés sont listés dans ep/textes_teaser.txt.

## Deux règles de travail

- Un outil ou un réglage nouveau sert à l'épisode suivant. Un épisode déjà validé reste tel quel : le refaire pour l'aligner coûte un réencodage de plus, et chaque passage du son en AAC avec les réglages par défaut de ffmpeg remplace une partie des aigus par du souffle.
- Pour chaque épisode, garder un master propre et les pistes de son à part : l'image montée sans habillage ni musique (ep/source_edit.mov, qui porte la voix et l'ambiance), la musique, et les bruitages (ep/<name>/sfx.wav). Une retouche repart alors du master et ne s'encode qu'une fois.

## Un titre de musique dans le montage

Pour une trend ou un générique, l'extrait d'un titre se pose avec la clé "musique" de ep/plan.py, lue par build_serie.py. C'est une liste d'extraits, chacun un dictionnaire :

- `fichier` : le mp3 ou le wav du titre.
- `debut` et `fin` : le passage, en secondes du titre.
- `t` et `ancre` : l'instant du montage où tombe l'ancre, et la place de l'ancre dans l'extrait, en secondes après `debut` (l'entrée du groupe, un mot chanté). Sans ancre, l'extrait part à `t`.
- `lufs` : la sonie visée, -14 par défaut. `mesure=(a, b)` la fait mesurer sur le passage fort du titre et pas sur son introduction. `gain` impose un multiplicateur à la place.
- `db` : un décalage après ce calage. Avec -9, une introduction qui joue sous une voix laisse la voix devant.
- `fondu_in` et `fondu_out`, en secondes.

L'extrait est posé après la mise à niveau de la voix, à sa vitesse et à sa hauteur d'origine. Il est écrit à part dans ep/<name>/musique.wav, à garder avec le master, et entre dans le journal des bruitages. Pendant l'extrait, le son du montage se tait (un segment de son naturel à `gain_abs=-60` dans edl.py) et aucun bruitage ne tombe dessus. Deux extraits du même titre qui se suivent, le premier fini en fondu là où le second commence en fondu, font une remontée de niveau sans coupure. Pour caler une entrée de basse et de batterie, lire l'énergie du titre sous 150 Hz.

Le kit ne contient aucune musique : les droits d'un titre restent l'affaire de celui qui publie.

## La version YouTube

YouTube bloque dans le monde entier un Short de plus d'une minute qui porte une revendication Content ID active, quelle que soit la politique de l'ayant droit. Quelques secondes d'un titre connu suffisent. Pour YouTube, on sort donc une version à part : aucun titre du commerce, une musique de fond libre de droits sous toute la vidéo, l'image validée copiée telle quelle. Les autres réseaux gardent leur version.

- `python3 serie/version_youtube.py VIDEO MUSIQUE SORTIE.mp4` pose la musique sous le son du montage : -22 LUFS seule, 6 dB plus bas quand quelqu'un parle (seuil de parole à -26 dBFS), 6 dB plus haut sur les 3,9 dernières secondes, celles de la signature. `--fin-naturelle` cale la vraie fin d'un morceau qui finit sur un coup sur la dernière image ; un morceau qui finit en long fondu se cale avec `--debut-musique`. Le mélange revient à -14 LUFS, le son est encodé une seule fois et l'image n'est pas réencodée.
- VIDEO : un montage sans le titre. Si la seule version finie en porte un, `python3 serie/retirer_titres.py FINAL.mp4 ep/<name>/musique.wav SORTIE.mkv` le retire avec la piste de musique gardée avec le master : il la retranche, alignée à l'échantillon près, puis coupe ce qui en reste par une porte. Le rapport donne la trace restante (vers -50 dB).
- La musique : un modèle de musique local (ACE-Step par exemple, avec `[Instrumental]` en paroles et le style décrit en anglais, dont "steady background groove under speech") ou une bibliothèque sans revendication. Demander un tiers de plus que la durée de la vidéo, le modèle finit souvent avant. Deux morceaux à proposer à l'écoute.
- Contrôles : même empreinte du flux vidéo que la source (`ffmpeg -v error -i X -map 0:v:0 -c copy -f md5 -`), puis kit/verify.py.

## Le teaser

Une story verticale de huit secondes, à publier avant la sortie, par exemple avec le sticker compte à rebours d'Instagram.

- Les plans viennent des rushs, pas du montage final, qui porte déjà les sous-titres, les chapitres et la barre de progression. Trois plans d'action d'une seconde et demie, puis un plan large d'au moins 3,2 secondes qui continue sous le carton de fin.
- Le sujet de l'épisode n'apparaît pas. L'accroche se règle dans serie.json ou dans ep/teaser.py (ACCROCHE).
- Un sticker Instagram reste affiché pendant toute la story. Sa place, de x = 180 à 900 et de y = 1230 à 1530, ne reçoit aucun texte, et l'action des plans doit se lire au-dessus : recadrer avec v=dict(z, cx, cy). La planche la montre en pointillés.
- Instagram recouvre le haut et le bas d'une story : rien d'important au-dessus de y = 250 ni au-dessous de y = 1580.
- Le carton de fin reprend le gabarit du titre d'ouverture sur le dernier plan flouté et assombri.
- Un pop accompagne l'accroche et chaque ligne du carton, un whoosh le passage au flou. La sonie est ramenée à -14 LUFS.
- Un teaser sur une trend, sans carton : FIN = [] dans ep/teaser.py retire le carton, le flou, le whoosh et les pops de fin. La fin est alors dans les plans, par exemple un arrêt sur image tenu jusqu'au bout avec le titre de la trend seul (SON). extra(a, TOTAL), dans le même fichier, ajoute un habillage propre au teaser (une flèche qui entre sur l'arrêt sur image) ; ses textes vont dans TEXTES_EXTRA, et PLANCHE ajoute des instants à la planche.
- Quand il ne reste que le montage final déjà habillé : FENETRE fait passer les plans dans une fenêtre aux coins ronds, posée sur leur propre image floutée, et v=dict(cy=...) la cadre sur la bande sans sous-titres, chapitre ni barre. SON pose alors le son à la main, extrait par extrait, et SOUS_TITRES écrit la phrase dite.

## La story de jour de match

Une story verticale de 10 à 20 secondes, montée sur place avec deux ou trois vidéos du téléphone : une phrase dite en selfie, l'ambiance de la salle, un détail du jour. story.py la fabrique à la charte de la série ; ses réglages sont décrits en tête du script.

- Les plans viennent des vidéos telles qu'elles arrivent (`fichier=` dans PLANS, comme pour le teaser). Une vidéo HDR du téléphone passe par la conversion habituelle ; une vidéo déjà en SDR, par exemple une 720p envoyée par une messagerie, est seulement mise à l'échelle.
- La phrase dite en selfie se pose au mot près (SON, avec les temps des mots de transcribe.py), et chaque bout de phrase passe sur ce qu'il annonce : on parle de l'ambiance, on voit la salle. Les mots s'affichent en sous-titres (SOUS_TITRES_MOTS) ou en pastilles (PASTILLES), jamais les deux pour le même bout de phrase.
- Quand le téléphone passe de la caméra arrière au selfie pendant l'enregistrement, la vidéo garde un trou d'environ 0,6 s sans image alors que le son continue, et le premier mot tombe souvent dedans. Ouvrir sur un autre plan et faire commencer la voix 0,2 s avant la coupe vers le selfie.
- Selfie face à une fenêtre : la conversion habituelle peut rendre le visage orange. Une table de couleur.py mesurée sur un blanc du décor (un plafond), avec `--brule 0.78 0.91 --expo 0.68`, le corrige ; le plan la prend avec `lut=`.
- Carton de fin : étiquette du haut (ETIQUETTE), deux lignes Anton (FIN), horaires en pastilles alignées (INFOS), lieu en petites capitales (LIEU). Les horaires et le lieu se reprennent d'une annonce déjà publiée, jamais devinés.
- La bande du bas (ZONE_STICKER) reste vide pour la mention du club, posée ensuite dans Instagram : le club peut alors repartager la story.
- La voix passe par un compresseur (`filtre=` sur son extrait) et RABOT laisse le limiteur raboter les crêtes brèves : sans eux, la sonie restait vers -18 LUFS au lieu de -14.
- Un pop posé sous la voix peut disparaître : `outils/oreilles.py synchro` le signale (en avance, avec une faible corrélation), et un gain plus fort sur la pastille (sixième valeur de PASTILLES) le fait ressortir.
- CRF 20 : un fichier plus léger, à télécharger sur un téléphone, sur place.

## Quand le lieu complique l'image ou le son

- Image trop jaune (éclairage coloré). `python3 serie/couleur.py mesurer RUSH SECONDES x0 y0 x1 y1` mesure une zone qui devrait être blanche, `python3 serie/couleur.py table ep/couleur/lieu.cube RV BV` fabrique la table de couleur, `python3 serie/couleur.py apercu RUSH SECONDES TABLE.cube image.jpg` la montre sur une image. L'EDL la donne par rush : `LUTS = {"120000": "/chemin/lieu.cube"}`. Comparer les rushs entre eux : le téléphone ne règle pas toujours sa balance des blancs de la même façon (`--rouge`). Regarder un visage très éclairé avant de valider (`--brule 0.78 0.91`).
- Voix dans un lieu bruyant. `python3 serie/voix_nette.py RUSH [RUSH ...]` écrit c<rush>/audio48k_net.wav : crêtes écrêtées réparées, bruit baissé de 18 dB au plus (`RUSH:30` pour aller à 30), timbre rééquilibré. Le débruiteur prend une voyelle tenue (un "euh" qui dure) pour un ronflement et l'efface, la voix baisse d'un coup : le script la rend de lui-même, la réécoute pour laisser le bruit du lieu dehors ("Bruit derrière un mot", plus bas) et range les passages rendus dans c<rush>/voix_rendue.json. Avec `VOIX_NETTE = True` dans l'EDL, les segments de parole prennent ce fichier. Le son final se fait alors avec `python3 serie/mixage.py ep SORTIE.mp4`, après le rendu.
- Souffle sous toute l'interview. Une nappe d'ambiance prise près d'une ventilation, remontée par la mise à niveau, et une voix nettoyée trop peu donnent un souffle continu, pénible au casque, qui ne se voit ni sur la sonie, ni sur les crêtes, ni sur une planche. Trois gestes : pas de nappe par défaut, `voix_nette.py RUSH:30` quand le lieu souffle, et fond.py. `python3 serie/fond.py ep` donne l'écart entre la voix et les creux entre les mots, segment par segment, dès le montage assemblé (code 1 sous 30 dB). `python3 serie/fond.py ep --baisser --garder RUSH` baisse ce qui reste dans les creux sans toucher aux mots et écrit ep/base_net.wav, que mixage.py prend à la place de base.wav ; `--garder` donne les rushs dont le son compte (une balle, un geste). À relancer après chaque assemble.py.
- Bruit derrière un mot ou une phrase, comme si on avait voulu couvrir quelque chose. Deux causes, et aucune ne se voit sur la sonie :
  - un bruitage long posé sous une voix (une vague, une explosion, une foule). Sous quelqu'un qui parle, un bruitage tient en une demi-seconde ; un son long se garde pour un moment sans parole. `python3 outils/oreilles.py synchro VIDEO` signale ceux qui passent plus de 0,6 s à moins de 14 dB de la voix ("À écouter") : les raccourcir ou les baisser, sauf s'ils sont voulus ;
  - une voyelle rendue par voix_nette.py revient avec le bruit du lieu, qu'on n'entend nulle part ailleurs. Accélérée de 1,2 à 2,25 fois, elle n'est plus prise pour un ronflement : `reecouter` la fait réentendre au débruiteur et à un second (GTCRN), garde de chaque écoute ce qui est de la voix, et ne touche à rien quand la voix y perdrait. Sur vingt-cinq passages d'essai, le bruit baisse de 1 à 9 dB dans treize. Le script marque "À ÉCOUTER" ceux qui gardent leur bruit. Compter quatre secondes de calcul par passage.
- Voix sur un plan de coupe. Le son d'un plan de coupe passe sous l'interview. `python3 serie/voix_nette.py --voix RUSH t0 t1` dit si quelqu'un parle près du téléphone ; dans ce cas, garder l'image et prendre le son d'un autre plan (`nat_clip`, `nat_a`).
- Écho sous la signature. Un segment muet prend `gain_abs=-120`, pas -60 : la mise à niveau de hyperframes/poser.py remonte d'une quinzaine de décibels ce qui passe seul, et une phrase du rush laissée à -60 sous le plan de fin s'entend une seconde fois.
- Retoucher le son seul, quand l'image ne change pas : `python3 serie/assemble.py ep/edl.py --audio-only`, fond.py, `python3 serie/build_serie.py ep/plan.py ass` (les bruitages ; l'habillage doit sortir identique), mixage.py, puis `python3 hyperframes/poser.py ... --image VERSION_PRECEDENTE.mp4`, qui reprend l'image telle quelle, sans la réencoder.
- Texte derrière les têtes quand il y a du monde. Le détourage du kit cherche un seul sujet. Avec deux personnes au premier plan et d'autres derrière, `python3 serie/derriere_rvm.py ep/plan.py` calcule les mêmes fichiers avec un détourage vidéo stable d'une image à l'autre (Robust Video Matting, GPL-3.0, téléchargé à la première utilisation), puis `build_serie.py ... fin` pour la signature.
- Miniature tachée (mouvement, visage très éclairé). `python3 serie/image_miniature.py RUSH SECONDES TABLE.cube image.png` prend l'image en 4K, lisse les taches de couleur et rend la netteté ; miniature.py accepte ensuite ce fichier.

## Refaire l'image d'un segment

assemble.py garde chaque morceau d'image converti dans pieces/. On fabrique ses propres images (un fichier .npy, 1080x1920, BGR), puis `python3 serie/poser_images.py images.npy RUSH début nb_images [zoom cx cy]` les pose à la place du morceau, et assemble.py relancé les reprend. Le segment garde sa place et son son dans edl.py. Exemples complets dans le dossier recettes.

- Une image qui n'existe dans aucun rush (affiche, arrêt sur image) : donner au segment un bout de rush d'ambiance sans paroles, en `kind="nat"`, et un zoom qui ne sert nulle part ailleurs (1.61, 1.62...), pour que son morceau soit unique.
- Arrêt sur image : prendre l'image qui suit la dernière image du segment précédent, sur la même grille (début du segment + k/30), pour que le mouvement s'arrête sans saut. Un éclair blanc de quatre images et un cadre qui se resserre de quelques pour cent suffisent à le rendre voulu.
- Options de son d'un segment : `gain_abs` (niveau imposé), `son_fin` (le son s'arrête alors que l'image continue) et `son_fondu` (durée de ce fondu, 0,12 s par défaut).
- Avant de relancer assemble.py sur un montage déjà transcrit, copier timemap.json et words_raw.json dans un autre dossier : transcrire.py en a besoin pour reprendre les segments déjà relus, et assemble.py les écrase.
- Un rush d'ambiance se relit à la machine avant de servir de nappe (`python3 serie/tw.py RUSH t0 t1`) : une voix inconnue sous l'interview s'entend tout de suite.
- Une nappe bouclée s'entend comme une boucle dans les moments calmes, et elle sonne faux sous un plan tourné ailleurs. Prendre un extrait long, garder la nappe basse et l'arrêter avant un tel plan. Et avant tout, se demander s'il en faut une : une nappe de souffle s'entend comme une ventilation (plus haut).

## Poser une palette dans une vidéo finie

`python3 serie/incruster.py plan.json` pose une palette télé (hyperframes/LISEZ-MOI.md, "La palette télé") dans une vidéo déjà finie, sans refaire l'épisode. Le format du plan est en tête du script.

- Il faut deux fichiers : la vidéo finie, et l'image montée sans habillage (ep/source_edit.mov), qui sert à rejouer l'action. Rejouer l'action depuis la vidéo finie rejouerait aussi les sous-titres et les pastilles.
- Une palette ajoute une dizaine de secondes. YouTube et Instagram traitent autrement une vidéo de plus de trois minutes : `retirer` donne les passages qui sautent pour lui faire de la place.
- Une coupe se cherche dans la vidéo finie, image par image : entre deux plans, entre deux mots, et jamais là où un titre ou une pastille est encore à l'écran.
- `barre` redessine la barre de progression du début à la fin : sa couleur, sa hauteur, et l'instant de l'ancienne vidéo où elle finit. Sans cette clé, l'image n'est pas touchée.
- Tout le reste vient de la vidéo finie, encodée une fois de plus : partir de la meilleure version, jamais d'une version réencodée pour une plateforme. Le son n'est pas remis à niveau.
- Regarder d'abord un passage : `--essai 150:172` ne rend que ces secondes de la sortie. Compter une dizaine de minutes de calcul pour trois minutes de vidéo, sur deux cœurs.
- Le son seul à refaire : `--image RENDU.mp4` reprend l'image d'un rendu déjà fait, telle quelle, et `son` dans le plan donne une piste corrigée (wav) à la place du son de la source. Une quinzaine de secondes, et l'image ne perd rien.

## Zone utile d'Instagram

Sur un reel en 1080 x 1920, Instagram recouvre le bas de l'image (légende, compte, bandeau du son), la droite (boutons) et le haut. Rien d'important sous y = 1440, dans les 230 px de droite (x > 850) ni au-dessus de y = 230. La charte s'y tient :

- Carton de nom : de y = 1240 à 1415, à partir de x = 64 (Y_CARTON dans charte.py, valeur par défaut de carton_nom). Un nom ou une activité trop longs rapetissent pour s'arrêter avant x = 850.
- Sous-titres : centrés sur y = 1400. Pendant un carton de nom, ils passent au-dessus, sur y = 1120 (Y_SOUS_TITRES_CARTON, valeur par défaut de caption_y_low).
- Signature de fin (fin.py et ../hyperframes/projet/fin.html) : remontée de 120 px (REMONTEE). Le nom et l'activité ont leur ligne de base sur 907 et 973 ; les pastilles vont de 1041 à 1134, de 1157 à 1250 et de 1272 à 1365, et la dernière, grossie par le rebond du ballon, de 1265 à 1372. Sans cette remontée, l'appel à s'abonner tombait de 1391 à 1485, à cheval sur la bande du bas.
- Le nom et l'activité de la signature sont centrés : au-delà de 620 px de large (environ 13 lettres pour le nom, 35 signes pour l'activité), ils entrent dans la bande de droite.
- Dans un plan d'épisode, ne pas forcer `y=` sur le carton ni `caption_y_low` : les valeurs par défaut suivent la charte (exemple/plan.py).

## Pièges

- Au-delà de deux minutes et demie, mettre "crf": 20 dans le plan si un outil de transfert limite la taille des fichiers.
- Un texte derrière les têtes est recalculé dès que source_edit.mov change. Si les images sous le texte n'ont pas bougé, une clé ("cle" dans le plan) reprend le calcul déjà fait.
- Une pastille ou une étiquette se lit en une seconde. Si le plan se termine plus tôt, la laisser sur le début du suivant, et vérifier ses temps dans overlay.ass avant le rendu complet.
- "caption_stops" coupe un sous-titre au changement de plan, pour qu'il ne déborde pas sur le titre ni sur le plan de fin.
- Lire des images avec ffmpeg hors de ces scripts : préciser la matrice bt709 à la lecture et à l'écriture, sinon les couleurs du morceau se décalent. À la lecture, ajouter `flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp` au filtre scale : sans ces options, ffmpeg arrondit toujours vers le bas et assombrit l'image d'un niveau sur 255 à chaque passage. Un passage seul ne se voit pas, plusieurs s'ajoutent.
- Le filtre ass de ffmpeg 6.1 convertit ses couleurs avec la matrice BT.601 alors que la vidéo est en BT.709 : les couleurs vives de l'habillage (pastilles, cartons, mot courant des sous-titres) sortaient décalées, un vert vif perdait une quinzaine de niveaux. charte.compenser_ass corrige chaque couleur du fichier .ass avant le rendu (build_serie.py, teaser.py, story.py). Pour refaire à l'identique un rendu d'avant cette correction : "ass_709": False dans le plan.
- Si le plan de fin dure plus longtemps que la signature posée dessus (3,9 s), hyperframes/poser.py tient la dernière image de la signature jusqu'à la fin du montage.

## L'exemple

exemple garde la structure d'un épisode : edl.py, sous_titres.py, plan.py, teaser.py et miniature.json. Les rushs, les temps et les textes sont fictifs : la structure sert de modèle.
