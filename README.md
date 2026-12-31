# kit-montage-reels

Un kit pour monter des vidéos courtes et verticales (Reels, Shorts, TikTok) avec un agent IA comme Claude, en français. Vous filmez une prise de parole au téléphone, l'agent la transcrit mot à mot, coupe les silences, ajoute zooms, sous-titres dynamiques, bandeaux, chapitres, mots qui passent derrière la tête, une chute et une carte de fin, puis rend un fichier prêt à publier.

Tout tourne avec ffmpeg et Python, sans abonnement ni service payant. Les modèles (transcription, détourage) sont téléchargés une fois et tournent sur le processeur.

Le kit a servi à monter de vraies vidéos publiées, et les réglages comme les pièges notés dans le skill viennent de là.

## Ce qu'il sait faire

- Monter une prise de parole en selfie : coupe des silences et des hésitations, zooms alternés, sous-titres mot à mot avec le mot prononcé en couleur, bandeaux bas de tiers, listes qui s'empilent au rythme de la voix, chapitres, barre de progression, titre d'accroche, chute (flash, boom, tampon), carte de fin, miniature.
- Partir de la vidéo telle que le téléphone la donne (HDR, 4K, 60 images par seconde) : analyze.py le repère, kit/sdr.py la ramène au format du montage.
- Éclairer une vidéo tournée le soir, quand les visages sont restés dans le noir : kit/eclairer.py les débouche et garde l'ambiance du décor, avec une image avant/après à regarder d'abord.
- Choisir l'accroche : trois ouvertures de familles différentes, chacune en trois couches (première image, phrase dite, texte à l'écran), puis un contrôle des trois premières secondes du rendu.
- Transcrire en français : Parakeet en plusieurs passes, qui garde le bloc le mieux transcrit quand le modèle bascule en anglais, et Whisper en relecture si besoin.
- Caler chaque mot sur la voix avec WhisperX (alignement forcé), pour des sous-titres mot à mot qui s'allument au bon moment : sur un essai, l'écart aux bords des phrases passe de 236 ms à 20 ms.
- Couper sur une musique avec librosa : tempo, grille des temps, premiers temps des mesures, drop, et une boucle libre de droits au même tempo pour un aperçu.
- Faire un film de lancement ou un teaser tout en motion design avec cinetic, à une version épinglée.
- Faire passer un mot en grand derrière la personne, grâce à un détourage image par image.
- Tenir une série d'épisodes à la même charte : titre d'ouverture, cartons de nom, pastilles, signature de fin, miniature, teaser pour les stories.
- Animer l'ouverture et la signature de la série avec HyperFrames : deux vagues qui ondulent et un ballon en 3D (foot, tennis ou tennis de table) qui rebondit dessus. Elles se posent aussi sur un épisode déjà monté, à la place de l'ancien habillage.
- Rattraper un lieu difficile : lampes jaunes, voix dans le bruit, deux personnes au premier plan avec du monde derrière.
- Truquer une image (recettes) : un ballon qui rentre dans le panier, un arrêt sur image avec émoji, une affiche détourée, une fin musicale, un clip généré par IA remis au format vertical.
- Animer des calques avec HyperFrames : compteurs qui roulent, pastilles qui claquent, éclats et reflets. Les mêmes existent en Remotion (dossier remotion).
- Poser sept effets animés sur une vidéo, avec leurs bruitages : navigateur animé, téléphone en 3D, titre en éclat de verre, orbite 3D autour de la tête, arrêt sur image annoté, snap zoom avec whoosh, conversation qui envahit l'écran. Un plan JSON les décrit, hyperframes/effets.py les rend et les pose. Et un glitch, l'image qui saute avec son petit son, à poser depuis un script de montage (hyperframes/glitch.py).
- Rejouer une action comme les consultants à la télévision, avec le même plan : retour en arrière, ralenti, arrêts éclairés, trajectoire tracée, anneau sous les pieds du joueur, étiquettes et chrono mesuré sur les images. Le joueur et la balle sont suivis d'après quelques clics (hyperframes/LISEZ-MOI.md, "La palette télé").
- Poser six animations avec le même plan : texte animé (cinq façons d'amener un titre), graphique animé qui n'arrondit aucun chiffre, chiffre ou logo en particules, loupe de verre sur un document, transition entre deux plans, écran partagé avant/après.
- Habiller une vidéo de skate ou de BMX comme un jeu d'arcade, en gros pixels : le nom de chaque figure, ses points qui filent vers le score, le combo qui monte, la chute (hyperframes/LISEZ-MOI.md, "Les gros pixels"). Le même outil pose n'importe lequel des 244 effets de pixelFX.
- Montrer un chiffre avec une pluie de ballons, un par licencié ou par match : ils tombent, rebondissent sur le chiffre et s'entassent, avec un bruit par rebond (hyperframes/LISEZ-MOI.md, "La pluie de ballons").
- Dessiner à la craie, comme un entraîneur sur son tableau : le terrain se trace, puis les joueurs, puis les flèches, calés sur ce qu'il dit. Ou écrire un mot ou un chiffre sur l'image, à la craie ou à la bombe de peinture, avec le bruit de chaque trait (hyperframes/LISEZ-MOI.md, "La craie et la bombe").
- Faire des pages de carrousel où le texte ne bouge pas et où l'écran d'un téléphone est une vidéo : une appli filmée image par image, un site qui défile, quelqu'un qui parle.
- Poser des bruitages libres de droits, calés sur l'impact.
- Écouter les sons à la place de l'agent, avec earshot : classer des bruitages candidats, en fabriquer en code, et vérifier sur la vidéo finie que chacun tombe à moins de 40 ms de l'image.

## Ce qu'il faut

- Python 3.12 ou plus récent, ffmpeg compilé avec libass (filtre ass) et zimg (filtre zscale, pour les vidéos HDR et pour éclairer une vidéo sombre).
- Environ 1 Go de disque pour les modèles (Whisper en option : 1 Go de plus ; les oreilles du kit, earshot, en option : 1,4 Go de plus ; le calage des mots, WhisperX, en option : 1,5 Go de plus).
- En option : Node.js 22 ou plus récent avec Chrome ou Chromium pour les calques HyperFrames (ouverture, signature, compteurs, pastilles, effets et animations), Node.js et npm pour les calques Remotion, Playwright et son Chrome sans écran pour les pages de carrousel (carrousel/LISEZ-MOI.md), un PC Windows avec carte NVIDIA pour générer des plans avec WanGP.

## Installer

```
git clone <adresse de ce dépôt>
cd kit-montage-reels
bash kit/setup.sh ~/models            # ajouter --whisper pour la relecture Whisper, --oreilles pour earshot,
                                      # --whisperx pour le calage des mots, --rythme pour librosa
```

setup.sh installe ses paquets Python en versions exactes, avec l'empreinte de chaque fichier (`kit/paquets.txt`, posés par `kit/paquets.py`). Le calage des mots fait de même pour ce que WhisperX demande (`kit/paquets-whisperx.txt`) ; PyTorch s'installe à part, à sa version exacte. pip refuse tout fichier qui n'est pas dans la liste. Un paquet que vous avez déjà reste à sa version, sauf s'il ne convient pas : un paquet de la liste ne l'accepte pas (un numpy trop ancien pour scipy), ou son module ne se charge plus après ce changement (un opencv-python-headless compilé pour l'ancien numpy). Il passe alors à la version de la liste, et le script le dit. Si vous avez opencv-python à la place d'opencv-python-headless, le kit s'en sert tel quel ; s'il ne se charge plus après un tel changement, le script s'arrête et vous dit de le retirer avant de relancer. Quand le script s'arrête en route, il retire les paquets qu'il venait d'ajouter et le dit. Un paquet qu'il a déjà remplacé garde sa nouvelle version, avec ce dont elle a besoin. Si pip ne peut pas remplacer un paquet posé par le système, installez le kit dans un environnement à part (`python3 -m venv`). `--oreilles` et `--rythme` installent earshot et librosa à part, sans liste, avec ce qu'ils demandent. Les listes sont faites pour Linux (PC et ARM), jusqu'à Python 3.14 (3.13 pour WhisperX, là où PyTorch a ses roues). Sur un Python plus récent, ajoutez-le à `PYTHONS` dans `outils/verrou.py`, puis lancez `python3 outils/verrou.py` (pip 26 ou plus) : il refait `kit/paquets.txt`. La liste de WhisperX suit les Python de `outils/whisperx.json`. Sur un autre système, installez d'abord vous-même sherpa-onnx, onnxruntime, opencv-python-headless, numpy, pillow, scipy et fonttools : ce qui est déjà là et convient n'est pas touché.

Modèles ailleurs que dans ~/models : `export U2NET=<dossier>/u2net_human_seg.onnx` avant les scripts qui détourent (texte derrière la tête, effets).

Pour Claude : copiez le dossier `skills/montage-reels` dans vos skills (`~/.claude/skills/` pour Claude Code, ou ajoutez-le comme skill dans l'application). L'agent lit le SKILL.md et suit la procédure.

## Monter une première vidéo

```
mkdir travail && cp ma_video.mp4 travail/source.mp4 && cd travail
python3 ../kit/analyze.py source.mp4 .
# vidéo de téléphone en HDR, 4K ou 60 i/s : analyze.py le dit, alors
# python3 ../kit/sdr.py source.mp4 source_sdr.mp4, puis analyze.py et le plan sur source_sdr.mp4
# visages dans le noir : python3 ../kit/eclairer.py source.mp4 à la place de sdr.py, puis tout sur source_eclairee.mp4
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

## Éclairer une vidéo tournée le soir

Un entraînement sous les projecteurs, un selfie devant des illuminations : le téléphone règle l'image sur les lampes, et les visages restent dans le noir. `kit/eclairer.py` prend la vidéo sombre et rend la même, éclairée, avec le son d'origine.

```
python3 kit/eclairer.py ma_video.mp4 --essai      # une image avant/après, sur trois moments, en une minute environ
python3 kit/eclairer.py ma_video.mp4              # toute la vidéo : ma_video_eclairee.mp4 et son avant/après
```

- Donnez-lui le fichier du téléphone. Une copie passée par une messagerie a perdu les détails des zones sombres ; l'original, souvent en HDR, en garde beaucoup.
- Regardez l'image avant/après, puis réglez avec `--force` : 0,8 pour plus discret, 1,3 pour plus fort. Une peau foncée doit le rester : si un visage sort plus clair qu'en vrai, baissez.
- Comptez trois quarts d'heure de calcul par minute de vidéo sur un ordinateur à deux cœurs. `--de 12 --a 40` n'éclaire que ce passage, en secondes.
- La vidéo éclairée est déjà au format du montage (1080p, 30 images par seconde au plus, SDR) : ne la repassez pas par sdr.py, continuez avec analyze.py.

Comment il fait : chaque image est fusionnée avec ses voisines pour effacer le grain ; les personnes sont détourées et leurs visages repérés ; la couleur que les lampes posent sur tout ce qui est sombre se mesure sur les cheveux et les vêtements, puis se retire ; enfin tous les visages montent du même nombre de crans. Le décor garde sa lumière, sauf s'il est dans le noir lui aussi : un terrain mal éclairé remonte avec les joueurs.

Un visage flou reste flou, et au-delà de quinze fois la lumière d'origine, du grain reste dans les ombres : l'outil annonce de combien il éclaire. Si la vidéo n'est pas sombre, il le dit et ne touche à rien. Essayé sur un selfie à contre-jour devant des illuminations (onze à seize fois plus de lumière sur le visage), sur une interview au bord d'un terrain sous les projecteurs (deux à trois fois plus), et sur cette interview assombrie huit fois exprès (dix à treize fois plus).

## Les dossiers

| Dossier | Contenu |
| --- | --- |
| kit | Le montage d'une prise de parole : analyse, transcription, coupe, habillage, rendu, contrôle, miniature. Et l'éclairage d'une vidéo tournée le soir. |
| skills/montage-reels | Le skill de l'agent : procédure, réglages, pièges, format du plan. |
| exemples | Un plan d'exemple pour une prise de parole. |
| serie | Une série d'épisodes à partir de plusieurs rushs : liste de montage, plans de coupe, charte, signature, teaser, miniature. |
| hyperframes | Les calques animés, rendus avec HyperFrames : ouverture et signature de la série en vagues, compteurs, pastilles, et les sept effets, les six animations, la palette télé, les gros pixels, la pluie de ballons, la craie et la bombe à poser sur une vidéo. |
| carrousel | Des pages de carrousel en vidéo : un texte immobile, et un téléphone dont l'écran joue une appli, un site ou un extrait. Un exemple complet, avec une petite appli inventée. |
| recettes | Les trucages, scripts commentés à adapter à chaque plan. |
| remotion | Les mêmes compteurs et pastilles en Remotion, pour les vidéos qui en ont déjà. |
| ia | Générer des plans (WanGP, Gemini) et des voix (VoiceStudio). |
| sfx | Les bruitages libres de droits et leur calage. |
| outils | Chercher, mesurer, écouter et ranger de nouveaux bruitages ; contrôler leur synchro (earshot) ; refaire les listes de paquets (verrou.py). |

## Mettre vos couleurs

- Prise de parole : `kit/charte.json` (fond, accent, texte, tampon, papier). Un plan peut aussi désigner sa propre charte : `"charte": "ma_charte.json"`.
- Série : `serie/serie.json` (nom de la série, couleurs, signature de fin, textes du teaser).
- Compteurs et pastilles HyperFrames : en tête de `hyperframes/projet/assets/js/serie.js`.
- Calques Remotion : `remotion/src/charte.ts`.
- Ouverture et signature en vagues : en tête de `hyperframes/projet/ouverture.html` et de `hyperframes/projet/fin.html` (`:root`).
- Sept effets et animations : en tête de `hyperframes/projet/assets/js/effets.js` (CHARTE), ou la clé `charte` du plan.
- Pages de carrousel : elles prennent les couleurs de la série ou celles de la prise de parole (clé `charte` du plan), ou les vôtres (clé `identite`).

Les couleurs livrées sont neutres, à remplacer par les vôtres.

## Bruitages

`sfx` contient soixante bruitages : seize trouvés sur Openverse et vingt et un pris dans le dépôt Barty-Bart/motion-graphics (`boom-3`, `boom-4`, `clavier-2`, `ding-1` à `ding-4`, `montee-1`, `montee-2`, `pop-3` à `pop-7`, `tic-1` à `tic-3`, `whoosh-4` à `whoosh-7`), tous sous licence CC0, seize fabriqués par earshot (`foule-2`, `verre-1`, `clavier-1`, `clic-1`, `obturateur-1`, `feutre-1`, `vague-1`, `interrupteur-1`, `ping-1`, `rebond-1`, `buzzer-1`, `craie-1` à `craie-3`, `bombe-1`, `bombe-2`) et sept calculés pour le kit (`neon-1`, et les sons de jeu d'arcade de `outils/sons_arcade.py` : `points-1`, `combo-1` à `combo-4`, `perdu-1`) : aucun crédit à mettre dans les vidéos. Un plan les appelle par leur rôle : bombe (le souffle d'une bombe de peinture), boom, buzzer (la mauvaise réponse d'un jeu télévisé), clavier, clic, clochette, combo (un arpège, plus haut à chaque figure), craie, ding (un tintement de réussite), feutre, foule, interrupteur (un tableau électrique qu'on coupe), montee (deux secondes qui montent et arrivent pile sur l'instant demandé), neon (un tube qui hoquette puis tient), obturateur, perdu (une gamme qui dégringole), ping (une balle de ping-pong sur la raquette), points (trois notes), pop, porte, rebond (la même balle sur la table), sifflet, tampon, tic (un tout petit clic), toc, vague (elle enfle, casse et se retire), verre et whoosh. `sfx/sons.json` donne pour chacun son gain et l'instant de son impact, pour qu'un boom ou un pop tombe pile sur l'image. Quand un rôle a plusieurs sons, ils passent à tour de rôle. Pour en ajouter un, regardez d'abord dans le dépôt Barty-Bart/motion-graphics (dossier skills/sound-effects/sfx) si c'est un son d'habillage, souffle, impact ou montée : il en a près de quatre-vingt-dix autres, libres aussi. Un son de la vraie vie se fabrique avec earshot (section suivante). S'il n'a pas ce son, ou que ses prises ne conviennent pas : ajoutez un rôle dans `sfx/commande.json`, puis `python3 outils/openverse.py commande sfx/commande.json candidats`, `python3 outils/sons.py analyser candidats --planches planches` et `python3 outils/sons.py ranger candidats ROLE NUMERO`. Si votre agent ne joint pas api.openverse.org, l'action GitHub "Sons Openverse" fait la recherche à sa place et dépose les candidats sur la branche depot-sons.

## Les oreilles du kit (earshot)

Un agent ne peut pas écouter un son. earshot (github.com/Leonxlnx/earshot, licence MIT) le fait pour lui : deux modèles d'analyse audio, CLAP et un étiqueteur AudioSet, reconnaissent un son, classent des candidats et repèrent chaque événement d'une vidéo. Il fabrique aussi des sons, sans réseau, à partir d'un catalogue de 922 modèles ; ceux des choses réelles sont refaits à partir d'enregistrements du domaine public. La version utilisée est épinglée dans `outils/earshot.json`.

```
python3 outils/oreilles.py installer                                    # earshot, PyTorch pour processeur, deux modèles (1,1 Go)
python3 outils/oreilles.py fabriquer ROLE "a crowd cheering" --prises 3  # des prises à trier et ranger avec sons.py
python3 outils/oreilles.py classer fabriques/ROLE "a crowd cheering"     # classe des prises ou des candidats à l'écoute
python3 outils/oreilles.py ecouter son.wav                              # ce qu'earshot entend
python3 outils/oreilles.py synchro Ma_video.mp4                         # chaque bruitage à moins de 40 ms de l'image
```

Les scripts qui posent des bruitages (kit/build.py, serie/build_serie.py, serie/mixage.py, hyperframes/poser.py, hyperframes/episode.py) écrivent à côté de leur vidéo un journal, `NOM.bruitages.json` : un repère par son, avec l'instant où il doit tomber. `synchro` le lit et retrouve chaque son dans la vidéo finie par corrélation avec son fichier, à la milliseconde près, même sous la voix ou la musique. Il dit pour chacun : calé, en retard ou en avance (et de combien), impact décalé (un son qui frappe posé par son début), introuvable ou saturé. Plusieurs sons décalés d'autant signalent une piste entière qui a glissé à une étape du montage. Il signale aussi un bruitage qui dure plus de 0,6 s sous une voix, qu'on entend alors comme un bruit derrière la personne.

Pour un bruitage qui manque, earshot passe en premier. Une écoute à l'aveugle les a départagés : six sifflets d'arbitre et six foules, notés de 1 à 5 sans savoir qui était qui, au même volume ; dans chaque série, les trois meilleures prises d'earshot et les trois meilleurs candidats d'Openverse selon `classer`. Moyenne d'earshot 3,3, d'Openverse 3,0. Gardez la meilleure prise si le modèle qu'earshot a choisi est bien la chose demandée (`fabriquer` l'écrit à côté de chaque prise) et si `classer` la dit nette ou bonne ; sinon, passez par Openverse.

Les modèles se téléchargent depuis Hugging Face et l'index de PyTorch. Si l'agent travaille dans un espace qui ne les joint pas, une version GitHub d'un dépôt peut les porter : la variable `OREILLES_DEPOT` (propriétaire/dépôt) désigne ce dépôt, et `installer` les y prend avec gh. Avant d'installer quoi que ce soit d'une telle version, le kit compare son manifeste à l'empreinte gardée dans `outils/modeles-empreintes.json` : sans empreinte lisible, ou si elle ne correspond pas, rien ne s'installe. La note de ce fichier dit comment la relever. Si la version ne se lit pas du tout (dépôt mal nommé, gh absent de la machine), `installer` le dit et revient au téléchargement direct. earshot ne juge ni le goût, ni l'accord d'une musique avec la vidéo, ni le genre ou l'humeur d'une musique, ni ce qui se dit : ça, c'est à vous de l'écouter.

## Caler les mots (WhisperX)

Parakeet transcrit bien mais pose les mots à peu près. WhisperX (github.com/m-bain/whisperX, licence BSD-2-Clause, version épinglée dans `outils/whisperx.json`) recale chaque mot sur la voix par alignement forcé, sans toucher au texte.

```
python3 kit/caler_mots.py installer                                     # WhisperX, PyTorch pour processeur, le modèle du français
python3 kit/caler_mots.py audio16k.wav words.json words_cale.json --silences silences.json
python3 kit/caler_mots.py ep/base16k.wav ep/words.json ep/words_cale.json --montage ep/timemap.json   # un épisode de la série
```

Pour un épisode de la série, il passe après `aligner.py`, sur le texte relu. `--montage` cale chaque segment à part, pour qu'un mot ne se pose pas sur la voix du plan voisin. Les nombres écrits en chiffres sont lus comme on les dit.

WhisperX vit dans son propre environnement Python (`WHISPERX_VENV`, ~/.venv-whisperx par défaut), parce qu'il demande une autre version de PyTorch que les oreilles. Pour le français, le script lui donne le modèle wav2vec2-large-xlsr-53-french de Jonatas Grosman (licence Apache 2.0) à la place de celui qu'il prend par défaut, VoxPopuli, sous licence CC BY-NC 4.0 (sans usage commercial). Il étire parfois le dernier mot d'une phrase dans le silence qui suit : le script ramène ce bord au début du silence. Le rapport (`words_cale_rapport.json`) dit de combien chaque mot a bougé, combien tombaient dans un silence avant et après, et quels passages gardent les temps de Parakeet. Sans `--silences`, il repère les silences lui-même. Les roues de PyTorch et le modèle se téléchargent depuis l'index de PyTorch et Hugging Face ; un espace qui ne les joint pas peut les prendre dans une version GitHub d'un dépôt, que désigne `WHISPERX_DEPOT`. Le manifeste de cette version passe le même contrôle que celui des oreilles, avec l'empreinte gardée dans `outils/modeles-empreintes.json` ; si la version ne se lit pas, le script s'arrête.

Un essai sur 27 secondes de voix de synthèse en français, dont on connaît le début et la fin de chaque phrase : écart médian aux bords des phrases de 236 ms avec Parakeet seul, 20 ms après calage, et plus aucun mot posé dans un silence. Une voix de synthèse est plus nette qu'un selfie dans la rue : regardez vos premiers sous-titres calés sur une planche.

## Le rythme d'une musique (librosa)

```
python3 kit/rythme.py analyser musique.mp3 rythme.json --planche rythme.png --clic clic.wav
python3 kit/rythme.py boucle 124 60 boucle.wav --intro 4                # boucle libre de droits au même tempo
```

Il donne le tempo, une grille fixe calculée sur tous les temps (t = t0 + n x période), les premiers temps des mesures (une estimation : `--premier-temps T` l'impose), l'énergie de chaque mesure, le drop, des coupes toutes les mesures et toutes les deux mesures, et les attaques les plus fortes. La planche montre tout cela sur la forme du son ; clic.wav pose un clic sur chaque temps de la grille, à écouter pour vérifier. librosa (github.com/librosa/librosa, licence ISC) ne juge ni le goût ni l'humeur d'une musique. Essais sur deux boucles fabriquées (124 BPM et 97 BPM décalée de 0,73 s) : tempo, premier temps et drop justes à quelques millisecondes près.

## Films en code (cinetic)

cinetic (github.com/Leonxlnx/cinetic, licence MIT, version épinglée dans `outils/cinetic.json`) fait écrire et rendre par l'agent un film de motion design : film de lancement, teaser, démonstration d'appli, typographie animée. `python3 outils/cinetic.py preparer` récupère la version épinglée, vérifie son commit et ffmpeg 6, puis dit quelle fiche suivre. Pour un nouveau film, c'est Studio : une méthode et des outils en Python (effets de composition, mesure du rythme, comparaison de musiques, contrôle du fichier fini), avec le moteur de rendu de votre choix, HyperFrames par exemple. Le kit Remotion de la version 2 est livré avec, pour reprendre un film déjà commencé : il demande Node 22 et un Chrome, et sa licence est rappelée dans LICENCES-TIERS.md.

Comptez beaucoup de calcul : avec les premières versions, son auteur mesurait en moyenne 95 minutes et 626 000 tokens par film, et il n'a rien publié pour la 3, qui n'a pas encore servi à un film avec ce kit. Son catalogue de musiques et de sons ne contient que des liens, chacun avec sa licence, et un proxy peut les refuser : les bruitages du kit font l'affaire.

## Règles d'usage

- Un plan réaliste généré ou truqué par IA porte une étiquette "généré par IA" à l'image, et se signale comme tel sur la plateforme qui le demande.
- On ne clone pas la voix de quelqu'un sans son accord.
- Le kit ne contient aucune musique du commerce. Les droits d'un morceau ajouté à une vidéo restent l'affaire de celui qui publie.

## Licences

Le code du kit est sous licence MIT (fichier LICENSE). Les modèles, logiciels, polices et sons utilisés gardent leur propre licence : voir LICENCES-TIERS.md. Certains ne sont gratuits que pour un usage personnel ou non commercial (WanGP, les voix par défaut de VoiceStudio, Remotion au-delà d'une petite structure).
