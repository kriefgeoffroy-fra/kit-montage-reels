# Ouverture et signature en vagues (HyperFrames)

HyperFrames (HeyGen, licence Apache 2.0) rend une vidéo à partir d'une page HTML, image par image, toujours à l'identique. Ce dossier s'en sert pour animer l'ouverture et la signature de fin d'une série d'épisodes (dossier serie) : deux vagues qui ondulent, et un ballon en 3D qui rebondit dessus.

Versions épinglées dans package.json : hyperframes 0.9.106, gsap 3.13.0 et three 0.159.0. Il faut Node.js 22 ou plus récent, ffmpeg, et Chrome ou Chromium. preparer.sh coupe la télémétrie de HyperFrames.

## Ce qu'il y a

- `projet/ouverture.html` : l'ouverture, 1,9 s. Deux bandes de vagues montent du bas, l'étiquette au nom de la série claque, le nom du club monte avec la seconde vague, le ballon sort de l'eau, retombe sur la crête et la remonte en roulant, puis tout repart vers le bas. Elle remplace le titre d'ouverture de serie/charte.py et se pose au même instant que lui, sur le premier plan qui suit l'ouverture sur l'action.
- `projet/fin.html` : la signature de fin, 3,9 s. Les vagues, les instants et les textes de serie/fin.py (panneau blanc, nom, fonction, trois pastilles), mais les vagues ondulent et le ballon traverse le haut de l'image, rebondit sur la première vague, qui se creuse, puis repart. La pastille "Abonnez-vous" sursaute au rebond.
- `projet/assets/js/balles.js` : les ballons en 3D, foot et tennis, avec des textures peintes au chargement. Un autre ballon s'ajoute dans PEINTRES (sa texture) et MATIERE (son rendu).
- `rendre.py` : rend l'une ou l'autre en calque transparent (MOV ProRes 4444), ou en aperçu MP4 sur un fond d'essai.
- `poser.py` : pose les calques sur le montage avec leurs bruitages (whoosh, pops, un toc quand le ballon touche la vague), floute le plan sous la signature comme serie/fin.py, remet le son à -14 LUFS et nettoie le fichier.
- `remplacer.py` : pour un épisode déjà monté, dont l'ancien titre et l'ancienne signature sont gravés dans l'image, refait les images qu'ils occupent avec les nouveaux calques posés sur un fond propre. Le son d'origine reste tel quel, avec ses bruitages ; seuls s'ajoutent ceux qui manquent (le toc du ballon).

## Mode d'emploi

```bash
bash hyperframes/preparer.sh            # une fois, avant le premier rendu
cd hyperframes
python3 rendre.py ouverture --club "Nom du club" --sport foot -o ouverture.mov
python3 rendre.py fin --sport foot -o fin.mov
python3 poser.py montage.mp4 sortie.mp4 --ouverture ouverture.mov@1.5 --fin fin.mov@118.2
```

Le nombre après @ est l'instant du montage, en secondes, où le calque démarre. Sur un processeur sans carte graphique, chaque calque se rend en moins d'une minute.

- Dans un nouveau montage, le plan de l'épisode n'a ni `C.titre` ni clé "fin" (ni leurs bruitages), et le plan large de fin reste nu : les deux calques se posent ensuite avec poser.py.
- `--info "SAMEDI À 15 H"` ajoute à l'ouverture une pastille sous les vagues, pour annoncer un match par exemple.
- Pour juger une proposition avant le montage : `python3 rendre.py fin --sport tennis --apercu -o apercu_fin.mp4`.
- Les textes de la signature (nom, fonction, site, compte, appel) sont des variables de fin.html : leurs valeurs par défaut sont en tête du fichier.
- Épisode déjà monté : `python3 remplacer.py plan.json`, avec le format du plan en tête du script. Sous la signature, le fond est la dernière image propre, figée puis floutée comme serie/fin.py ; sous l'ouverture, des images préparées à part (fond.npy).

## Vos couleurs

En tête de projet/ouverture.html et de projet/fin.html (`:root`) : les deux couleurs des vagues, l'encre des textes et la couleur de l'étiquette. Les valeurs livrées sont celles de serie/serie.json.

## Pièges

- Sur un épisode déjà monté, le nouveau calque ne cache pas l'ancien habillage : l'ancien titre n'est pas au même endroit que la nouvelle ouverture, et le panneau blanc de la signature laisse voir 14 % de ce qu'il y a dessous. D'où le fond propre de remplacer.py, jamais l'ancien habillage sous le nouveau.
- Quand l'ancien titre est posé sur un plan qui bouge, aucune image propre de ce plan n'existe sous le titre. On refait le plan depuis son rush, avec la conversion et la table de couleur du montage (serie/assemble.py, serie/couleur.py), recalé image par image. Ne jamais figer le plan à la place : l'arrêt se voit. Si le rush manque, le demander.
- Les bruitages de l'ancien habillage restent dans le son : poser le nouveau calque au même instant que l'ancien, pour que ses pops tombent avec les nouveaux textes, et n'ajouter que ce qui manque.
- Le son se réencode le moins possible : chaque passage en AAC 192 kb/s avec les réglages par défaut de ffmpeg (substitution de bruit, stéréo d'intensité) remplace une partie des aigus par du souffle, et après trois retouches d'un même épisode un son de gymnase prend un fond bruyant. Les scripts encodent en AAC 256 kb/s avec `-aac_pns 0 -aac_is 0` ; pour une retouche de plus, repartir du son de la version la plus ancienne qui reste.
- Tout ce qui bouge dépend du temps, c'est la règle de HyperFrames : pas de hasard sans graine fixe, pas de minuterie. Les vagues et le ballon se dessinent dans l'événement hf-seek, les textes suivent la ligne de temps GSAP.
- Le rendu se passe d'Internet : gsap et three viennent de npm et sont copiés dans projet/assets/lib, les polices viennent de serie/polices (Poppins et Anton, OFL). Si HyperFrames ne télécharge pas son Chrome, preparer.sh et rendre.py prennent celui du système (variable PUPPETEER_EXECUTABLE_PATH).
- Le rendu dans le nuage (HyperFrames Pro, avec un compte HeyGen) est payant : le kit rend tout sur la machine.
