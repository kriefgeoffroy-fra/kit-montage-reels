# kit-montage-reels

Un kit pour monter des vidéos courtes et verticales (Reels, Shorts, TikTok) avec un agent IA comme Claude, en français. Vous filmez une prise de parole au téléphone, l'agent la transcrit mot à mot, coupe les silences, ajoute zooms, sous-titres dynamiques, bandeaux, chapitres, mots qui passent derrière la tête, une chute et une carte de fin, puis rend un fichier prêt à publier.

Tout tourne avec ffmpeg et Python, sans abonnement ni service payant. Les modèles (transcription, détourage) sont téléchargés une fois et tournent sur le processeur.

Le kit a servi à monter de vraies vidéos publiées, et les réglages comme les pièges notés dans le skill viennent de là.

## Ce qu'il sait faire

- Monter une prise de parole en selfie : coupe des silences et des hésitations, zooms alternés, sous-titres mot à mot avec le mot prononcé en couleur, bandeaux bas de tiers, listes qui s'empilent au rythme de la voix, chapitres, barre de progression, titre d'accroche, chute (flash, boom, tampon), carte de fin, miniature.
- Partir de la vidéo telle que le téléphone la donne (HDR, 4K, 60 images par seconde) : analyze.py le repère, kit/sdr.py la ramène au format du montage.
- Choisir l'accroche : trois ouvertures de familles différentes, chacune en trois couches (première image, phrase dite, texte à l'écran), puis un contrôle des trois premières secondes du rendu.
- Transcrire en français : Parakeet en plusieurs passes, qui garde le bloc le mieux transcrit quand le modèle bascule en anglais, et Whisper en relecture si besoin.
- Faire passer un mot en grand derrière la personne, grâce à un détourage image par image.
- Tenir une série d'épisodes à la même charte : titre d'ouverture, cartons de nom, pastilles, signature de fin, miniature, teaser pour les stories.
- Animer l'ouverture et la signature de la série avec HyperFrames : deux vagues qui ondulent et un ballon en 3D qui rebondit dessus. Elles se posent aussi sur un épisode déjà monté, à la place de l'ancien habillage.
- Rattraper un lieu difficile : lampes jaunes, voix dans le bruit, deux personnes au premier plan avec du monde derrière.
- Truquer une image (recettes) : un ballon qui rentre dans le panier, un arrêt sur image avec émoji, une affiche détourée, une fin musicale, un clip généré par IA remis au format vertical.
- Animer des calques avec HyperFrames : compteurs qui roulent, pastilles qui claquent, éclats et reflets. Les mêmes existent en Remotion (dossier remotion).
- Poser sept effets animés sur une vidéo, avec leurs bruitages : navigateur animé, téléphone en 3D, titre en éclat de verre, orbite 3D autour de la tête, arrêt sur image annoté, snap zoom avec whoosh, conversation qui envahit l'écran. Un plan JSON les décrit, hyperframes/effets.py les rend et les pose. Et un glitch, l'image qui saute avec son petit son, à poser depuis un script de montage (hyperframes/glitch.py).
- Poser des bruitages libres de droits (CC0), calés sur l'impact.
- Écouter les sons à la place de l'agent, avec earshot : classer des bruitages candidats, en fabriquer en code, et vérifier sur la vidéo finie que chacun tombe à moins de 40 ms de l'image.

## Ce qu'il faut

- Python 3.12 ou plus récent, ffmpeg compilé avec libass (filtre ass).
- Environ 1 Go de disque pour les modèles (Whisper en option : 1 Go de plus ; les oreilles du kit, earshot, en option : 1,4 Go de plus).
- En option : Node.js 22 ou plus récent avec Chrome ou Chromium pour les calques HyperFrames (ouverture, signature, compteurs, pastilles, sept effets), Node.js et npm pour les calques Remotion, un PC Windows avec carte NVIDIA pour générer des plans avec WanGP.

## Installer

```
git clone <adresse de ce dépôt>
cd kit-montage-reels
bash kit/setup.sh ~/models            # ajouter --whisper pour la relecture Whisper, --oreilles pour earshot
```

Modèles ailleurs que dans ~/models : `export U2NET=<dossier>/u2net_human_seg.onnx` avant les scripts qui détourent (texte derrière la tête, effets).

Pour Claude : copiez le dossier `skills/montage-reels` dans vos skills (`~/.claude/skills/` pour Claude Code, ou ajoutez-le comme skill dans l'application). L'agent lit le SKILL.md et suit la procédure.

## Monter une première vidéo

```
mkdir travail && cp ma_video.mp4 travail/source.mp4 && cd travail
python3 ../kit/analyze.py source.mp4 .
# vidéo de téléphone en HDR, 4K ou 60 i/s : analyze.py le dit, alors
# python3 ../kit/sdr.py source.mp4 source_sdr.mp4, puis analyze.py et le plan sur source_sdr.mp4
python3 ../kit/transcribe.py audio16k.wav silences.json words.json ~/models
cp ../exemples/prise-de-parole/plan.py plan.py      # puis l'adapter : temps, textes, coupes
python3 ../kit/cut.py plan.py
python3 ../kit/captions.py plan.py
python3 ../kit/build.py plan.py behind
python3 ../kit/build.py plan.py all
python3 ../kit/verify.py Ma_video.mp4 "2,10,30" essai
python3 ../outils/oreilles.py synchro Ma_video.mp4      # avec les oreilles : chaque bruitage à moins de 40 ms
```

Le plan (`plan.py`) décrit toute la vidéo : coupes, inserts à protéger, textes, chapitres, chute. Son format est détaillé dans le SKILL.md. Avec un agent, vous n'écrivez rien : vous donnez la vidéo et vos consignes, il écrit le plan.

## Les dossiers

| Dossier | Contenu |
| --- | --- |
| kit | Le montage d'une prise de parole : analyse, transcription, coupe, habillage, rendu, contrôle, miniature. |
| skills/montage-reels | Le skill de l'agent : procédure, réglages, pièges, format du plan. |
| exemples | Un plan d'exemple pour une prise de parole. |
| serie | Une série d'épisodes à partir de plusieurs rushs : liste de montage, plans de coupe, charte, signature, teaser, miniature. |
| hyperframes | Les calques animés, rendus avec HyperFrames : ouverture et signature de la série en vagues, compteurs, pastilles, et les sept effets à poser sur une vidéo. |
| recettes | Les trucages, scripts commentés à adapter à chaque plan. |
| remotion | Les mêmes compteurs et pastilles en Remotion, pour les vidéos qui en ont déjà. |
| ia | Générer des plans (WanGP, Gemini) et des voix (VoiceStudio). |
| sfx | Les bruitages CC0 et leur calage. |
| outils | Chercher, mesurer, écouter et ranger de nouveaux bruitages ; contrôler leur synchro (earshot). |

## Mettre vos couleurs

- Prise de parole : `kit/charte.json` (fond, accent, texte, tampon, papier). Un plan peut aussi désigner sa propre charte : `"charte": "ma_charte.json"`.
- Série : `serie/serie.json` (nom de la série, couleurs, signature de fin, textes du teaser).
- Compteurs et pastilles HyperFrames : en tête de `hyperframes/projet/assets/js/serie.js`.
- Calques Remotion : `remotion/src/charte.ts`.
- Ouverture et signature en vagues : en tête de `hyperframes/projet/ouverture.html` et de `hyperframes/projet/fin.html` (`:root`).
- Sept effets : en tête de `hyperframes/projet/assets/js/effets.js` (CHARTE), ou la clé `charte` du plan.

Les couleurs livrées sont neutres, à remplacer par les vôtres.

## Bruitages

`sfx` contient des bruitages trouvés sur Openverse, sous licence CC0, et six fabriqués par earshot (`foule-2`, `verre-1`, `clavier-1`, `clic-1`, `obturateur-1`, `feutre-1`) : aucun crédit à mettre dans les vidéos. `sfx/sons.json` donne pour chacun son gain et l'instant de son impact, pour qu'un boom ou un pop tombe pile sur l'image. Pour en ajouter, fabriquez-le d'abord avec earshot (section suivante). S'il n'a pas ce son, ou que ses prises ne conviennent pas : ajoutez un rôle dans `sfx/commande.json`, puis `python3 outils/openverse.py commande sfx/commande.json candidats`, `python3 outils/sons.py analyser candidats --planches planches` et `python3 outils/sons.py ranger candidats ROLE NUMERO`. Si votre agent ne joint pas api.openverse.org, l'action GitHub "Sons Openverse" fait la recherche à sa place et dépose les candidats sur la branche depot-sons.

## Les oreilles du kit (earshot)

Un agent ne peut pas écouter un son. earshot (github.com/Leonxlnx/earshot, licence MIT) le fait pour lui : deux modèles d'analyse audio, CLAP et un étiqueteur AudioSet, reconnaissent un son, classent des candidats et repèrent chaque événement d'une vidéo. Il fabrique aussi des sons, sans réseau, à partir d'un catalogue de 922 modèles ; ceux des choses réelles sont refaits à partir d'enregistrements du domaine public. La version utilisée est épinglée dans `outils/earshot.json`.

```
python3 outils/oreilles.py installer                                    # earshot, PyTorch pour processeur, deux modèles (1,1 Go)
python3 outils/oreilles.py fabriquer ROLE "a crowd cheering" --prises 3  # des prises à trier et ranger avec sons.py
python3 outils/oreilles.py classer fabriques/ROLE "a crowd cheering"     # classe des prises ou des candidats à l'écoute
python3 outils/oreilles.py ecouter son.wav                              # ce qu'earshot entend
python3 outils/oreilles.py synchro Ma_video.mp4                         # chaque bruitage à moins de 40 ms de l'image
```

Les scripts qui posent des bruitages (kit/build.py, serie/build_serie.py, serie/mixage.py, hyperframes/poser.py, hyperframes/episode.py) écrivent à côté de leur vidéo un journal, `NOM.bruitages.json` : un repère par son, avec l'instant où il doit tomber. `synchro` le lit et retrouve chaque son dans la vidéo finie par corrélation avec son fichier, à la milliseconde près, même sous la voix ou la musique. Il dit pour chacun : calé, en retard ou en avance (et de combien), impact décalé (un son qui frappe posé par son début), introuvable ou saturé. Plusieurs sons décalés d'autant signalent une piste entière qui a glissé à une étape du montage.

Pour un bruitage qui manque, earshot passe en premier. Une écoute à l'aveugle les a départagés : six sifflets d'arbitre et six foules, notés de 1 à 5 sans savoir qui était qui, au même volume ; dans chaque série, les trois meilleures prises d'earshot et les trois meilleurs candidats d'Openverse selon `classer`. Moyenne d'earshot 3,3, d'Openverse 3,0. Gardez la meilleure prise si le modèle qu'earshot a choisi est bien la chose demandée (`fabriquer` l'écrit à côté de chaque prise) et si `classer` la dit nette ou bonne ; sinon, passez par Openverse.

Les modèles se téléchargent depuis Hugging Face et l'index de PyTorch. Si l'agent travaille dans un espace qui ne les joint pas, une version GitHub d'un dépôt peut les porter : la variable `OREILLES_DEPOT` (propriétaire/dépôt) désigne ce dépôt, et `installer` les y prend avec gh. earshot ne juge ni le goût, ni l'accord d'une musique avec la vidéo, ni le genre ou l'humeur d'une musique, ni ce qui se dit : ça, c'est à vous de l'écouter.

## Règles d'usage

- Un plan réaliste généré ou truqué par IA porte une étiquette "généré par IA" à l'image, et se signale comme tel sur la plateforme qui le demande.
- On ne clone pas la voix de quelqu'un sans son accord.
- Le kit ne contient aucune musique du commerce. Les droits d'un morceau ajouté à une vidéo restent l'affaire de celui qui publie.

## Licences

Le code du kit est sous licence MIT (fichier LICENSE). Les modèles, logiciels, polices et sons utilisés gardent leur propre licence : voir LICENCES-TIERS.md. Certains ne sont gratuits que pour un usage personnel ou non commercial (WanGP, les voix par défaut de VoiceStudio, Remotion au-delà d'une petite structure).
