---
name: montage-reels
description: "Monter une vidéo courte et verticale (Reel, Short, TikTok) à partir d'une prise de parole filmée au téléphone ou de rushs d'un tournage, avec le kit kit-montage-reels (ffmpeg et Python) : coupes, zooms, sous-titres mot à mot, texte derrière la tête, bandeaux, chapitres, chute, carte de fin, miniature, teaser, trucages, calques animés (HyperFrames). Éclairer une vidéo tournée le soir, aux visages sombres. Et faire des pages de carrousel : un texte immobile, un téléphone dont l'écran est une vidéo."
---

# Monter un reel avec kit-montage-reels

Le kit est un dépôt : kit (prise de parole), serie (épisodes à plusieurs rushs), recettes (trucages), hyperframes (calques animés : vagues, compteurs, pastilles, effets et animations), carrousel (pages de carrousel en vidéo), remotion (les mêmes compteurs et pastilles, ancienne version), ia (plans et voix générés), sfx (bruitages). Les scripts existent déjà : on les lance, on ne les réécrit pas. Ce qu'on écrit à chaque vidéo, c'est le plan (plan.py), et pour une série la liste de montage (edl.py).

## Ce que la personne attend en général

- Une version fidèle à ses consignes, et si elle le demande une version plus libre (recoupée, rythmée), livrées côte à côte.
- Une vidéo longue reste longue : pas de découpage en petites vidéos sans demande.
- Ses propres formules dans les bandeaux, courtes, sans reformulation.
- Un fichier prêt à publier : H.264 CRF 18, 1080x1920, 30 images par seconde, AAC 256k, son à -14 LUFS, sans métadonnées.
- Pas de texte incrusté qu'elle n'a pas relu : lister les textes avant le rendu (`python3 plan.py` pour une série, caption_text.txt pour les sous-titres).

## Prise de parole : la procédure

1. Préparer. Copier la vidéo dans un dossier de travail (`travail/source.mp4`), puis `bash kit/setup.sh ~/models` (ajouter `--whisper` pour une relecture Whisper, `--oreilles` pour earshot, qui écoute les bruitages et contrôle leur synchro : 1,4 Go de plus, `--whisperx` pour caler les mots sur la voix à l'étape 3 : 1,5 Go de plus, et `--rythme` quand le montage se coupe sur une musique). Les modèles se téléchargent depuis GitHub : 650 Mo pour la transcription, 170 Mo pour le détourage. Sans eux, il n'y a ni transcription ni texte derrière la tête, mais coupe, bandeaux, chapitres et chute restent possibles. `export U2NET=chemin/u2net_human_seg.onnx` si les modèles sont ailleurs. Sans option, setup.sh installe ses paquets Python en versions exactes, avec leurs empreintes (kit/paquets.txt) ; `--whisperx` fait de même pour ce que WhisperX demande (PyTorch à part, à sa version exacte), `--oreilles` et `--rythme` installent les leurs à part, sans liste. Si setup.sh s'arrête sur un paquet, voir "Installer" dans le README.
2. Analyser. `python3 kit/analyze.py source.mp4 .` écrit le format, les silences (silences.json), les coupures de plan (scenes.json : ce sont les inserts, photos, extraits) et des planches-contact dans look/. Regarder les planches : cadrage, place de la tête, ce qui est déjà incrusté, où finit la vidéo. Une vidéo de téléphone en HDR (HLG ou PQ, souvent du HEVC 10 bits), en 4K ou à 60 images par seconde : analyze.py le signale et s'arrête après le son et les silences. La convertir avec `python3 kit/sdr.py source.mp4 source_sdr.mp4`, en tâche de fond (compter dix fois la durée de la vidéo sur deux cœurs), puis relancer analyze.py sur source_sdr.mp4 et faire tout le reste avec. Sans conversion, les couleurs sortent fausses et chaque étape décode de la 4K. La transcription peut tourner pendant la conversion, sur le son déjà extrait. Si les visages sont dans le noir (une vidéo tournée le soir, une lampe ou des illuminations derrière la personne), passer par "Éclairer une vidéo du soir", plus bas, à la place de sdr.py.
3. Transcrire. `python3 kit/transcribe.py audio16k.wav silences.json words.json ~/models [--whisper]`, environ 2 minutes pour 7 minutes de vidéo. Puis caler les mots sur la voix : `python3 kit/caler_mots.py audio16k.wav words.json words_cale.json --silences silences.json` (WhisperX, environ 3 minutes pour 7 minutes de vidéo sur deux cœurs). Si le rapport est bon (aucun passage gardé tel quel, moins de mots dans un silence qu'avant), words_cale.json et words_cale.txt remplacent words.json et words.txt ; garder les originaux à côté. Les sous-titres mot à mot s'allument alors avec la voix : sur un essai, l'écart aux bords des phrases est passé de 236 ms à 20 ms. Le texte, lui, ne change pas. Relire words.txt (et words_whisper.txt) : noms propres, mots mal entendus, blocs partis en anglais. Les corrections vont dans le plan.
4. Choisir l'accroche, avant le plan (voir "Accroches" plus bas). Dans la transcription et les planches, repérer trois ouvertures de familles différentes. Pour chacune, ses trois couches : la première image (quelque chose bouge dès l'image 0 : un geste, un résultat, un avant/après), la phrase dite (une douzaine de mots au plus, telle que la personne l'a dite) et le texte à l'écran (six mots au plus, tirés de ses mots quand c'est possible). Les proposer, la recommandée en premier. Aucune phrase que la personne n'a pas dite ne passe pour la sienne.
5. Écrire le plan (format plus bas, modèle dans exemples/prise-de-parole/plan.py) : coupes, inserts à protéger, mots derrière la tête (8 au plus pour 7 minutes, 3 à 4 secondes chacun), bandeaux, listes, chapitres, chute, carte de fin. Plusieurs prises dans le même fichier : cut.py garde l'ordre du fichier. Pour placer une phrase d'une prise avant celle d'une autre, passer par la série (liste de montage, serie/LISEZ-MOI.md) ; c'est aussi ce qui décide des accroches possibles.
6. Rendre, en tâche de fond : `python3 kit/cut.py plan.py` (seulement si le plan a une section cut), `python3 kit/captions.py plan.py` (relire caption_text.txt), `python3 kit/build.py plan.py behind` (environ 25 secondes de calcul par seconde de texte derrière la tête), puis `python3 kit/build.py plan.py all` (environ deux fois la durée de la vidéo sur deux cœurs). Avant un rendu complet, essayer sur un extrait de 40 secondes (`ffmpeg -ss 0 -t 40 -i source.mp4 -c copy extrait.mp4`) avec un plan réduit.
7. Vérifier. `python3 kit/verify.py sortie.mp4 "t1,t2,..." tag`, puis regarder look/tag_verify.png : texte lisible, rien qui se chevauche, flash sur la vraie coupe, tampon sur le bon mot, carte de fin ; sonie proche de -14 LUFS ; métadonnées sans nom d'encodeur, et "traces de logiciel : aucune" à la fin du rapport de verify.py. Corriger le plan et relancer `build.py plan.py all` : les segments derrière la tête déjà calculés sont réutilisés. Puis les trois premières secondes : `ffmpeg -v error -y -i sortie.mp4 -vf "select='eq(n\,0)+eq(n\,15)+eq(n\,30)+eq(n\,60)+eq(n\,90)',scale=216:-1,tile=5x1" -frames:v 1 look/accroche.png` (images à 0 ; 0,5 ; 1 ; 2 et 3 secondes, à 30 i/s). L'image à 0,5 s et celle à 3 s ne doivent pas être pareilles (une carte fixe fait fuir), le sujet se comprend sans le son, le texte de l'accroche reste dans la zone sûre. Enfin, avec les oreilles installées : `python3 outils/oreilles.py synchro sortie.mp4` lit le journal des bruitages écrit à côté de la vidéo. Tous les sons doivent être "calés", à moins de 40 ms de leur instant. Un son en retard ou en avance : décaler son instant d'autant dans le plan et refaire le son ; un décalage commun à tous les sons : chercher l'étape qui a déplacé la piste ; "impact décalé" : le caler sur son impact (IMPACTS de vidlib.py).
8. Livrer, avec une ligne par fichier : ce qui a été fait, ce qu'il faut vérifier (un mot douteux des sous-titres par exemple), et la miniature si elle est demandée : `python3 kit/thumb.py source.mp4 TEMPS "TITRE" "SOUS-TITRE" "Texte de la boîte" "petit texte" Miniature`, sur une image où la personne regarde la caméra avec de la place au-dessus de la tête (le script affiche le haut de la tête ; en dessous de 420 px, changer d'image ou de zoom). Noter l'accroche retenue (date, vidéo, famille, les trois couches) pour la comparer plus tard à son taux de décrochage.

## Éclairer une vidéo du soir

`python3 kit/eclairer.py source.mp4 --essai` écrit en une minute environ une image avant/après : le moment le plus sombre de chaque tiers de la vidéo. La regarder, la montrer à la personne, puis lancer toute la vidéo en tâche de fond : `python3 kit/eclairer.py source.mp4 source_eclairee.mp4`. Compter trois quarts d'heure par minute de vidéo sur deux cœurs.

- Partir du fichier du téléphone, jamais d'une copie passée par une messagerie, ni de la sortie de sdr.py : l'original en HDR garde bien plus de détails dans le noir. La sortie est déjà en 1080p, à 30 images par seconde au plus, en SDR : analyze.py et tout le reste se font dessus.
- La force se règle sur l'image avant/après, avant le rendu : `--force 0.8` plus discret, `--force 1.3` plus fort. L'outil amène les visages à une luminosité donnée, sans savoir quelle peau il éclaire : si quelqu'un sort plus clair qu'en vrai, baisser la force. En cas de doute, demander à la personne.
- Rush long, montage court : monter d'abord sur la vidéo sombre pour choisir les passages, puis n'éclairer qu'eux (`--de 12 --a 40`, en secondes).
- L'outil dit de combien il éclaire. Au-delà de quinze fois, du grain reste dans les ombres et le visage perd en finesse : le dire à la livraison. Un visage flou reste flou.
- "Cette vidéo n'est pas sombre" (code de sortie 3) : garder la vidéo telle quelle.
- Regarder aussi la vidéo finie : les bords des cheveux, une personne qui entre dans le champ, un changement de plan.
- Il se sert de deux modèles, téléchargés au premier lancement (15 Mo) : Robust Video Matting pour détourer, YuNet pour trouver les visages. Leurs licences sont dans LICENCES-TIERS.md.

## Accroches

Les trois premières secondes décident si la vidéo est regardée, donc l'accroche se choisit avant d'écrire le plan.

- Trois propositions, de trois familles différentes, chacune en trois couches qui disent la même chose : la première image, la phrase dite, le texte à l'écran. Une phrase forte sur une image fixe ne fait que la moitié du travail : ce qui bouge à l'image compte plus que les mots.
- Une bonne phrase d'accroche se dit en moins de trois secondes (une douzaine de mots au plus), contient du concret (un nom, un chiffre, un lieu), porte un enjeu (ce qui change, pour qui), met l'essentiel d'abord et sait à qui elle parle. Ces critères repèrent bien les mauvaises accroches ; entre deux bonnes, les statistiques trancheront.
- Ni salut, ni "dans cette vidéo", ni titre avant l'action : la vidéo commence à la phrase qu'on atteindrait d'habitude à la sixième seconde.
- La vidéo tient ce que l'accroche promet. Une promesse qui déçoit se paie en temps de visionnage.
- Le texte de l'accroche : six mots au plus, à l'écran dès la première image, dans la zone sûre d'un reel en 1080x1920 (rien d'important au-dessus de y = 230, au-dessous de y = 1440, ni dans les 230 px de droite, que la légende et les boutons recouvrent).

Familles, chacune avec son piège :
- Démo à froid : on entre au milieu de l'action. Piège : une action qui met dix secondes à payer.
- Le chiffre : un chiffre vrai et sourcé. Piège : le chiffre qu'on ne peut pas sourcer, ou arrondi pour faire joli.
- La question telle qu'on la pose : la phrase exacte de quelqu'un. Piège : la reformuler, ou l'inventer.
- Avant, après : le résultat d'abord, puis le point de départ. Piège : trois changements à la fois, il en faut un.
- L'aveu : ce qu'on ne savait pas faire, ce qu'on a raté. Piège : un aveu qui ne coûte rien.
- L'échéance : une date réelle. Piège : l'urgence fabriquée, qui use toutes les suivantes.
- L'appel : un groupe précis. Piège : un groupe si large que personne ne se sent visé.
- Le seul, le premier : un superlatif vrai et vérifié. Piège : le superlatif mou.

Mesurer : depuis décembre 2025, Instagram donne pour chaque reel la part des vues passées dans les trois premières secondes (mesure reels_skip_rate de son API). Noter chaque accroche publiée avec ce taux : au bout de quelques semaines, ce journal dit quelles familles marchent pour le compte.

## Réglages qui marchent

- Coupe : silences de plus de 0,62 s, en gardant 0,22 s avant et 0,16 s après ; hésitations en coupes manuelles ; jamais dans un insert (protect). Résultat habituel : 10 % de durée en moins sans toucher au propos.
- Zooms : 1,0 et 1,14 en alternance toutes les 7 secondes de parole environ, ancrés sur le visage (face), jamais sur les inserts ni sur les 5 premières secondes.
- Texte derrière la tête : Inter Display Black, 180 à 290 px selon la longueur, blanc avec ombre portée, de droite à gauche en 3 à 4 secondes à hauteur de tête (y = 430), avec un whoosh léger. Le masque u2net englobe aussi ce qui est collé à la personne : parfait pour passer derrière la tête, inutilisable pour détourer la personne en entier.
- Bandeaux bas de tiers : boîte de la couleur de fond à 86 %, liseré de la couleur d'accent, Inter Display ExtraBold 62, glissement de 36 px à l'entrée, 3 à 6 secondes. Listes (stacks) : une ligne par mot prononcé, 50 à 54 px, à gauche.
- Sous-titres : cartes de 4 mots ou 24 caractères, mot courant à la couleur d'accent, ExtraBold 64, contour noir 6, à y = 1400 ; remontés à 1290 quand un bandeau est à l'écran (automatique) et à 360 quand un insert occupe le bas (captions_up). Pas de sous-titres sur un extrait tiers (nocap).
- Chapitres : pastille de fond avec un point d'accent en haut à gauche (tags), interrompue pendant les inserts. Barre de progression de 7 px en haut.
- Chute : flash à l'instant exact de la coupe (prendre la valeur de scenes.json, pas la fin de la phrase), tampon à l'instant du mot-clé (stamps) ; il peut aussi masquer un élément parasite de l'extrait.
- Son : loudnorm I=-14 TP=-1,5 LRA=11, limiteur à 0,94. Bruitages de sfx : boom sur le flash, whoosh sur chaque texte derrière la tête, pop sur les cartes, tampon quand le tampon se pose (0,12 s après son apparition). Sans le dossier sfx, des sons synthétisés prennent le relais.
- Export : libx264 preset fast, CRF 18, profil high, yuv420p, 30 i/s, AAC 256k 48 kHz sans substitution de bruit, faststart, son encodé en bitexact, puis copie sans métadonnées ni signature x264 (fait par build.py).
- Couleurs : kit/charte.json, ou "charte" dans le plan pour une charte propre à la vidéo.

## Pièges déjà rencontrés

- Parakeet bascule parfois en anglais sur un bloc : d'où les trois passes fusionnées. Un bloc encore en anglais se corrige avec `("replace", t0, t1, "texte")` dans le plan.
- Chaque texte derrière la tête coûte environ 90 secondes de calcul : lancer `build.py plan.py behind` tôt, pendant que le plan se termine.
- Deux rendus ffmpeg en parallèle sur deux cœurs se ralentissent l'un l'autre : les enchaîner.
- Un texte derrière la tête qui finirait après le début d'un insert est raccourci automatiquement ; un bandeau, non : vérifier ses temps à la main.
- Une pastille se lit en une seconde. Si le plan se termine plus tôt, la laisser sur le début du suivant, et vérifier ses temps dans overlay.ass avant le rendu complet.
- Un fait dit dans une interview (un chiffre, un numéro d'édition, un horaire) se compare au site de l'invité avant de s'écrire en grand. S'ils ne disent pas la même chose, ne rien écrire et le signaler à la livraison.
- `ffmpeg -ss` placé après `-i` garde les horodatages, ce qu'il faut pour essayer un .ass sur une image.
- Les mots d'un passage coupé sortent des sous-titres. Le premier mot d'une reprise reste, même s'il tombe dans la coupe : la transcription le place souvent 0,1 à 0,5 s trop tôt. Il peut donc s'allumer un peu avant la voix.
- Un snap zoom agrandit toute l'image : posé sur la vidéo finie, il grossit aussi les sous-titres et la barre de progression. Le poser sur base.mp4, après cut.py et avant build.py, puis reprendre ses bruitages dans la clé sfx du plan.
- Par défaut, le bandeau se pose à y = 1470, sous la limite de la zone sûre d'un reel : pour Instagram, le remonter avec la quatrième valeur de lower_thirds.
- Lire ou écrire des images avec ffmpeg hors des scripts : préciser la matrice bt709 dans les deux sens, sinon les couleurs du morceau se décalent, et les options de lecture données dans serie/LISEZ-MOI.md (Pièges), sinon l'image s'assombrit d'un niveau à chaque passage.
- Un encodeur peut rendre plus lourd que prévu (22 Mb/s à CRF 18 sur certaines machines) : au-delà de 2 min 30, passer à CRF 20 si un outil de transfert limite la taille des fichiers.
- Pour retirer la signature de x264 du flux au dernier passage : `-c copy -bsf:v filter_units=remove_types=6`.
- Une entrée ouverte avec `-ss X -t D` rend un son AAC plus court d'environ 45 ms (deux trames) : dans une concaténation, tout ce qui suit arrive trop tôt. Ouvrir le son sans `-t` et le couper avec `atrim` dans le graphe.
- L'encodeur AAC de ffmpeg écrit son nom et sa version dans le flux du son, et la copie finale sans métadonnées ne l'enlève pas : il faut `-flags:a +bitexact` à l'encodage. build.py, serie/build_serie.py et remotion/outils/poser.py le font ; un script qui encode le son lui-même doit le faire aussi. Contrôle : la ligne "traces de logiciel" de verify.py.
- Un son réencodé plusieurs fois prend un fond de souffle : chaque passage en AAC 192 kb/s avec les réglages par défaut de ffmpeg (substitution de bruit, stéréo d'intensité) remplace une partie des aigus par du bruit, et sur un son d'ambiance chargé ça s'entend après trois retouches. Garder le son tel quel (`-c:a copy`) quand il ne change pas ; sinon AAC 256 kb/s avec `-aac_pns 0 -aac_is 0`, en repartant de la version la plus ancienne qui reste.
- Un son qui frappe, posé par son début, s'entend en retard de tout ce qui précède son coup : toc-1.wav a le sien à 128 ms, quatre images. build.py, hyperframes/episode.py et hyperframes/poser.py le calent sur son impact, comme le boom, le pop et le tampon (IMPACTS de vidlib.py) ; un nouveau rôle qui frappe y va aussi. `oreilles.py synchro` le signale ("impact décalé").
- Une balle, un coup, un rebond visible à l'image : un son par contact, à l'image près, ou aucun. Un bruitage posé sur le mot pendant que l'image montre le geste s'entend désynchronisé, et un clic posé à côté se prend pour la balle. `ping` est la balle sur la raquette, `rebond` la même balle sur la table.
- Jamais un bruitage long sous une voix : une vague de 4,7 s ou une explosion de 1,6 s ne s'y entend pas comme un effet, c'est un bruit derrière la personne. Une demi-seconde au plus, le reste dans un moment sans parole. `oreilles.py synchro` signale ceux qui durent ("À écouter").
- Une nappe d'ambiance sous une interview s'entend comme une ventilation, ou comme une boucle dans les moments calmes : n'en poser une que si un micro coupe vraiment le son entre les phrases, avec un extrait long, un niveau bas, et l'arrêter avant un plan tourné ailleurs. Un bruit de fond ne se voit ni sur la sonie ni sur les images : le mesurer avant de livrer avec `python3 serie/fond.py ep` (30 dB d'écart au moins entre la voix et les creux entre les mots).
- Pour ôter une personne d'un plan d'une vidéo déjà finie, une image tenue se voit : une seconde figée saute aux yeux. Prendre plutôt un plan vivant du même rush, cadré et étalonné comme ses voisins, et redessiner par-dessus les textes de la vidéo (sous-titre, pastille) avec les mêmes réglages.
- Pour faire taire un mot dans une vidéo déjà finie sans réencoder tout le son : remplacer le passage par le bruit de la salle pris juste à côté (à l'endroit puis à l'envers, fondus à puissance constante de 20 ms), réencoder le son et ne garder de ce nouvel encodage que les trames AAC qui couvrent le passage, plus deux de marge. Les autres trames se recopient : le son sort du MP4 en ADTS (`-c copy -f adts`) et y revient avec `-itsoffset` de -1024/48000 s, pour retrouver le décalage de début de l'encodeur. Contrôle : hors de ces trames, le son décodé est identique à l'échantillon près.
- Un texte posé sur le geste le cache. Sur un geste sportif, tout se joue souvent à un endroit précis de l'image (les jambes, le ballon). Le texte s'efface avant le geste ou se pose ailleurs, et cela se contrôle sur les images du geste, pas sur la première image du plan.

## Les oreilles (earshot)

earshot (github.com/Leonxlnx/earshot, licence MIT, version épinglée dans outils/earshot.json) écoute à la place de l'agent : il reconnaît un son, classe des candidats et repère les événements d'une vidéo. Il fabrique aussi des bruitages, à partir d'un catalogue de 922 modèles ; ceux des choses réelles sont refaits à partir d'enregistrements du domaine public. Mode d'emploi dans le README, "Les oreilles du kit".

- `python3 outils/oreilles.py installer` (ou `setup.sh --oreilles`) : earshot, PyTorch pour processeur et les deux modèles, téléchargés depuis Hugging Face et PyTorch, ou pris dans la version GitHub du dépôt que désigne `OREILLES_DEPOT`. Dans ce second cas, l'empreinte du manifeste de la version doit être dans outils/modeles-empreintes.json, sinon rien ne s'installe. Si la version ne se lit pas du tout (dépôt mal nommé, gh absent de la machine), l'outil le dit et revient au téléchargement direct.
- Un bruitage qui manque : d'abord `fabriquer ROLE "description" --prises 3`, puis `classer fabriques/ROLE "description en anglais"` (dossier de même forme que celui des candidats : sons.py analyser et ranger s'en servent tels quels). Garder la meilleure prise si le modèle choisi par earshot est bien la chose demandée et si classer la dit nette ou bonne ; sinon, chercher sur Openverse et classer les candidats de la même façon. Ordre tranché par une écoute à l'aveugle (README, "Les oreilles du kit").
- `ecouter FICHIER`, et `synchro VIDEO` à l'étape 7.
- Le journal des bruitages : build.py, serie/build_serie.py, serie/mixage.py, hyperframes/poser.py et hyperframes/episode.py écrivent NOM.bruitages.json à côté de leur vidéo, et l'étape suivante le reprend. Un script qui pose des sons à sa façon doit en écrire un aussi (vidlib.write_journal) ; une vidéo sans journal se contrôle avec `--repere T:FICHIER[:ANCRE[:FIN]]`.
- Ce qu'il ne juge pas : le goût, l'accord d'une musique avec la vidéo, le genre et l'humeur d'une musique, la parole. Ne jamais dire qu'un son "sonne bien" sans un chiffre d'earshot : la personne juge à l'oreille.

## Couper sur une musique (librosa)

Dès qu'un montage se coupe sur une musique (trend, récap, teaser) : `python3 kit/rythme.py analyser MUSIQUE rythme.json --planche rythme.png --clic clic.wav`. Il donne le tempo, une grille fixe calculée sur tous les temps (t = t0 + n x période), les premiers temps des mesures, l'énergie de chaque mesure, le drop, et des coupes toutes les mesures et toutes les deux mesures.

- Changer de plan sur les premiers temps, garder le moment fort pour le drop. Regarder la planche.
- clic.wav, la musique avec un clic sur chaque temps (plus fort sur le premier de la mesure), est pour la personne : l'agent n'entend pas, et librosa ne juge pas le goût. Un premier temps qui sonne faux au clic s'impose avec `--premier-temps T`.
- Musique posée plus tard dans l'appli du réseau social : monter sur la grille dès la première image, dire à quelle seconde du morceau démarrer, et montrer un aperçu sur une boucle libre de droits au même tempo, `python3 kit/rythme.py boucle BPM SECONDES boucle.wav`.

## Films en code (cinetic)

Pour un film de lancement, un teaser ou une démonstration d'appli tout en motion design : cinetic (github.com/Leonxlnx/cinetic, licence MIT, version épinglée dans outils/cinetic.json). `python3 outils/cinetic.py preparer` récupère cette version, vérifie ffmpeg 6, puis dit quelle fiche suivre telle quelle : Studio (skills/cinetic-studio) pour un nouveau film, avec le moteur de rendu de son choix, HyperFrames par exemple.

- À garder pour les vidéos qui comptent : avec les premières versions, son auteur mesurait en moyenne 95 minutes et 626 000 tokens par film. Rien n'est publié pour la 3.
- Sans consigne, Studio part en 1920 x 1080 à 60 images par seconde, avec une seule ligne de texte, fine et courte : lui donner dès le départ le format vertical et la charte.
- Le kit Remotion de la version 2 est livré avec, pour reprendre un film fait avec lui. Remotion est gratuit pour un particulier ou une structure de trois personnes au plus, payant au-delà, et un organisme public n'y a droit qu'avec son accord écrit.
- Les règles de la personne (sa charte, ses textes, la zone utile du réseau) passent avant celles de cinetic.

## Format du plan (prise de parole)

```python
PLAN = {
    "name": "video", "output": "Ma_video",                # dossier de travail et nom du mp4 final
    "source": "/chemin/source.mp4", "fps": 30, "size": (1080, 1920),
    "clip_end": 180.0,                                    # couper la toute fin (bouton, noir)
    "cut": {"min_silence": 0.62, "keep_before": 0.22, "keep_after": 0.16, "zoom": 1.14, "zoom_every": 7.0,
            "manual": [(64.2, 66.0)]},                   # sans "cut", la source reste intacte
    "protect": [(90.0, 104.0)],                          # inserts : ni coupe, ni zoom, ni chapitre
    "nozoom": [(0.0, 5.0)],
    "face": (540, 640),                                   # ancre des zooms
    "end_card": {"dur": 4.5, "title": "Titre de fin", "sub": "Une phrase", "lines": ["@votre.compte", "votre-site.fr"]},
    "hook": {"t0": 0.25, "t1": 1.95, "title": "TITRE D'ACCROCHE", "sub": "sous-titre"},   # contour et ombre ; "contour": False pour un titre nu
    "cards": [(2.0, 5.0, "3", "un chiffre\\Net sa note", 120, 330)],   # gros chiffre + note
    "name_card": {"t0": 5.5, "t1": 9.5, "name": "Prénom Nom", "role": "Fonction"},
    "behind": [(11.0, 14.5, "MOT-CLÉ", 260)],             # temps source, taille
    "tags": [("Chapitre 1", 20.0, 50.0)],
    "lower_thirds": [(22.0, 25.5, "Une formule de la personne")],
    "stacks": [{"items": [("Premier", 110.0), ("Deuxième", 111.0)], "end": 118.0, "y0": 1250, "size": 50, "gap": 76}],
    "captions_over": [(30.0, 34.5, "Légende d'une photo", 1040, 1040)],
    "captions": True, "captions_up": [(29.9, 34.6)], "nocap": [(90.2, 103.8)],
    "corrections": [("sub", 6.0, 6.4, "mot entendu", "mot dit"), ("replace", 13.5, 14.3, "Texte exact."),
                    ("insert", 46.0, 50.0, "Mots manquants.")],
    "progress_bar": True,
    "flash": [160.5],                                     # instant de la coupe vers l'extrait final (scenes.json)
    "stamps": [{"t": 172.0, "l1": "LIGNE 1", "l2": "LIGNE 2"}],
    "sfx": [(112.0, "whoosh", 0.28)],                    # temps source, rôle (boom, whoosh, pop, tampon ou rôle de sfx), gain
    "charte": "ma_charte.json",                           # facultatif
}
# facultatif : def extra(a, m, MAIN, TOTAL): ... pour ajouter des événements ASS libres (a = objet Ass, m = temps source -> sortie)
```

Tous les temps sont ceux de la vidéo source ; build.py les convertit après la coupe.

Réglages facultatifs lus par build.py : `behind_y` (hauteur du mot derrière la tête, 430 par défaut, à descendre si la tête est plus bas dans l'image), `caption_y` (1400) et `caption_size` (64) des sous-titres, `captions_low` (plages où les sous-titres remontent à 1290), `x`, `y0`, `size` et `gap` des listes, `boom_gain` (0,45) et `tampon_gain` (0,40).

## Une série d'épisodes

Quand un épisode se monte à partir de plusieurs rushs (interview, plans de coupe, ambiance), passer par serie : liste de montage (edl.py), assemble.py, transcription par segment, plan à la charte de la série (serie.json), build_serie.py, signature de fin, miniature, teaser. Mode d'emploi complet et exemple dans serie/LISEZ-MOI.md et serie/exemple.

- Ne jamais couper au milieu d'un geste : le laisser aller au bout.
- Après serie/aligner.py, caler les mots sur la voix, segment par segment : `python3 kit/caler_mots.py ep/base16k.wav ep/words.json ep/words_cale.json --montage ep/timemap.json`. Si le rapport est bon, words_cale.json remplace words.json.
- Le motion design reste un appoint, mêlé aux vraies images : une scène animée là où l'image ne montre que deux personnes qui parlent (un chiffre, une liste, un gag), les vraies images pour l'action. Tout en animation, on ne voit plus ce qui se passe ; dans le doute, montrer deux dosages.
- Peu de bruitages, variés, jamais deux fois le même de suite : une trentaine pour deux minutes. Une pastille ou un carton ne recouvre jamais le geste.
- Quand l'invité présente plusieurs objets ou activités, les garder tous, en court, plutôt que d'en choisir un.
- Ouvrir sur l'action : une seconde et demie du geste le plus fort des rushs, avec une phrase à l'écran, avant le titre. L'accroche se choisit comme pour une prise de parole (étape 4) : c'est une des trois ouvertures à proposer.
- Une idée dite deux fois : n'en garder qu'une, et resserrer la fin plutôt que la laisser durer.
- Un plan de coupe ne doit pas porter la voix de quelqu'un d'autre : `python3 serie/voix_nette.py --voix RUSH t0 t1` le vérifie.
- Avant de livrer, regarder une planche du rendu et se demander si un blanc est blanc (chemise, tee-shirt) : sous des lampes jaunes, la conversion habituelle sort une image orange (serie/couleur.py corrige).
- Ouverture et signature animées : hyperframes (mode d'emploi dans hyperframes/LISEZ-MOI.md). Deux calques rendus avec HyperFrames, deux vagues qui ondulent et un ballon en 3D qui rebondit dessus : l'ouverture (1,9 s) prend la place du titre d'ouverture, au même instant que lui, et la signature (3,9 s) celle de serie/fin.py. Dans la signature, le ballon rebondit sur la vague puis retombe sur la pastille de l'appel, qui saute, s'élargit et montre la suite du texte ("Abonnez-vous, à bientôt"). Dans un nouveau montage, le plan n'a alors ni `C.titre` ni clé "fin" ; `rendre.py` fait les calques, `poser.py` les pose avec leurs bruitages.
- Épisode déjà monté, habillage gravé dans l'image : `python3 hyperframes/remplacer.py plan.json` refait les images de l'ancien titre et de l'ancienne signature sur un fond propre et garde le son d'origine. Un plan qui bouge ne se fige jamais sous le nouveau titre : il se refait depuis son rush, avec la conversion et la table de couleur du montage. Si le rush manque, le demander. Si seule la signature change : `python3 hyperframes/refaire_fin.py video.mp4 sortie.mp4 --calque fin.mov --depart N`, qui ne réencode que la fin et recopie le reste octet pour octet.

## Trucages, calques et plans générés

- Trucages : recettes/LISEZ-MOI.md. Chaque recette est calée sur un plan précis : reprendre la technique et régler les chiffres pour le nouveau plan.
- Calques animés (compteurs qui roulent, pastilles) : hyperframes/LISEZ-MOI.md. La version Remotion, plus ancienne, est décrite dans remotion/LISEZ-MOI.md.
- Sept effets à poser sur une vidéo (navigateur animé, téléphone 3D, titre en éclat de verre, orbite 3D, arrêt sur image annoté, snap zoom + whoosh, conversation qui envahit l'écran) : hyperframes/LISEZ-MOI.md, section Les sept effets. Un plan JSON les décrit et `python3 hyperframes/effets.py plan.json` les rend et les pose avec leurs bruitages ; l'orbite et le snap zoom trouvent la tête seuls. Un essai avec `--apercu` d'abord, puis le rendu complet et `outils/oreilles.py synchro` sur le fichier fini.
- Six animations, posées par le même plan que les sept effets (texte animé, graphique animé, chiffre ou logo en particules, loupe de verre sur un document, transition entre deux plans, écran partagé avant/après) : hyperframes/LISEZ-MOI.md, section Les animations. Un chiffre s'écrit tel qu'il est donné : le graphique n'arrondit rien et ne calcule rien, et des chiffres d'essai se disent dans le titre ou la source. Une animation se pose là où l'image ne montre que des personnes qui parlent (un chiffre, une liste, un document), sans les enchaîner. Le panneau du graphique et la feuille de la loupe tiennent par défaut dans la zone utile des Reels.
- La palette télé, posée par le même plan (`"type": "palette"`) : une action vue en vrai repart en arrière, se rejoue au ralenti et s'arrête deux ou trois fois sur ce qu'il faut voir, avec traits, étiquettes et chrono mesuré sur les images : hyperframes/LISEZ-MOI.md, section La palette télé. Lire les positions sur une planche (`suivi.py planche`), contrôler le suivi (`suivi.py verifier`) avant tout rendu, donner l'image sans habillage dans `rush`, ne jamais afficher une vitesse ou une distance qu'une vidéo de téléphone ne donne pas. Une par vidéo. Dans une vidéo déjà finie : `python3 serie/incruster.py plan.json`.
- Les gros pixels, posés par le même plan : `"type": "arcade"` habille une vidéo de figures (skate, trottinette, BMX) comme un jeu d'arcade, avec le nom de chaque figure, ses points, le combo, le score et la chute ; `"type": "pixels"` pose n'importe quel effet de pixelFX (confettis, étincelles, éclairs) : hyperframes/LISEZ-MOI.md, section Les gros pixels. Lire sur une planche (`suivi.py planche`) l'instant et l'endroit où la planche retouche le sol, et demander le nom de la figure à celui qui l'a faite. Avant un tournage : téléphone fixe, de profil, de la place au-dessus de la tête.
- La pluie de ballons, posée par le même plan (`"type": "ballons"`) : un chiffre en grand et autant de ballons qui tombent, rebondissent dessus et s'entassent : hyperframes/LISEZ-MOI.md, section La pluie de ballons. Le chiffre se vérifie à sa source, et un ballon vaut une personne ou un match. Une par vidéo ; si quelqu'un parle en même temps, `gain_sons` à 0,35.
- La craie et la bombe, posées par le même plan (`"type": "craie"`) : le tableau d'un entraîneur, avec le terrain, les joueurs et les flèches dessinés trait après trait, ou un mot, un chiffre, un cercle écrits sur l'image à la craie ou à la bombe de peinture (`"matiere": "bombe"`) : hyperframes/LISEZ-MOI.md, section La craie et la bombe. Le schéma vient de l'entraîneur, qui le regarde avant la publication. Un `t` sur un geste le cale sur un mot de sa phrase. Avant un tournage : lui demander d'expliquer l'action en quinze secondes, téléphone fixe, et photographier son tableau.
- Plans et voix générés par IA : ia/LISEZ-MOI.md. Un plan réaliste généré se livre en variante, dans un fichier à part, avec une étiquette "généré par IA" à l'image pendant tout le plan. Une voix ne se clone qu'avec l'accord de la personne.

## Pages de carrousel (texte fixe, téléphone vivant)

Pour un post en carrousel : un aplat de couleur, un gros texte qui ne bouge pas, et un téléphone penché dont l'écran est une vidéo. Chaque page est une vidéo de 1080 x 1350 où seuls les pixels de l'écran changent. Mode d'emploi, règles et pièges : carrousel/LISEZ-MOI.md ; exemple complet dans carrousel/exemple.

- Dans l'écran, au choix : une page web ou une appli filmée par carrousel/filmer.py (une scène par page, des gestes, l'heure choisie), un enregistrement d'écran, ou un extrait où quelqu'un parle, avec sa voix.
- Écrire le plan (JSON), l'essayer (`python3 carrousel/carrousel.py plan.json SORTIE --essai`, une photo par page), corriger ce qui sort en "À REVOIR", puis rendre sans `--essai`. Montrer film.mp4, les pages qui défilent en un seul fichier.
- Une idée par page, en une dizaine de mots, et ce que dit le texte se passe à l'écran. La première page porte l'accroche ("Accroches", plus haut). Une citation reste mot pour mot celle de la personne, sur l'extrait où elle la dit.
- Ne montrer que ce que l'appli ou le site fait vraiment, avec de vraies données si elles sont publiques, ou inventées et annoncées comme telles.
- Les textes se relisent avec la personne avant le rendu, comme les autres textes incrustés.

## Trends

Si la personne veut coller à une trend : au début du montage, une fois les rushs regardés, proposer deux ou trois idées en trois lignes chacune (le moment des rushs qui s'y prête, la trend et le lien avec le sujet, le son à fournir à la seconde près), et dire quand rien ne colle. Une trend tient souvent à un geste précis qu'on ne rattrape pas au montage : si la personne prévient avant un tournage, lui dire quel plan de dix secondes filmer. Pour qu'Instagram reconnaisse un son et rattache le reel à sa page, le laisser seul pendant l'extrait, à sa vitesse et à sa hauteur d'origine, sans voix ni bruitage par-dessus. Avancer le reste du montage sans attendre la réponse. Dans une vidéo de la série, l'extrait d'un titre se pose avec la clé "musique" du plan (serie/LISEZ-MOI.md, "Un titre de musique dans le montage") ; sous une voix, son introduction se met en retrait avec `db`. Sur YouTube, même un extrait court fait bloquer partout un Short de plus d'une minute : la version YouTube n'en garde aucun et prend une musique de fond libre de droits (serie/LISEZ-MOI.md, "La version YouTube").
