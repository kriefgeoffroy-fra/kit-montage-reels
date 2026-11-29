# Plans et voix générés par IA

Deux usages : un plan d'ambiance ou d'action qu'on n'a pas filmé, et une voix (lecture d'un texte, doublage). Dans les deux cas, la même règle : un plan réaliste généré se livre en variante, à côté de la version sans IA, avec une étiquette "généré par IA" à l'image pendant tout le plan ; une voix ne se clone qu'avec l'accord de la personne.

## WanGP, sur un PC Windows avec carte NVIDIA

WanGP (github.com/deepbeepmeep/Wan2GP) fait tourner des modèles vidéo ouverts sur une carte graphique grand public. Sa licence réserve le logiciel à un usage non commercial ; les vidéos produites restent libres d'usage.

Installer : copier le dossier wangp à côté de vos rushs, puis double-cliquer sur "Installer WanGP.bat". Le script (WanGP/installer-wangp.ps1) prend Git s'il manque, uv et Python 3.11, récupère WanGP, lance son installation automatique (PyTorch pour carte RTX, 10 à 20 minutes), vérifie la carte, règle le dossier de sortie (Plans IA, à côté du dossier WanGP) et écrit deux lanceurs. Il installe WanGP dans C:\IA (ou D:\IA si C: manque de place) et se relance sans risque. Son journal (WanGP/installation.log, etat.txt, installation.json) permet à un agent de suivre l'installation à distance.

Lancer : "Lancer WanGP.bat", écrit par l'installation. L'interface répond sur http://localhost:7870.

Repères, sur une carte de 8 Go avec Wan 2.1 texte vers vidéo 1.3B :

- Compter environ quatre minutes par clip de 81 images en 480x832 et 20 étapes. Le clip sort à 16 images par seconde, soit cinq secondes.
- Un paragraphe par clip : plusieurs paragraphes séparés par une ligne vide mettent autant de clips en file.
- Le fichier produit garde ses réglages (texte, graine, modèle) dans son champ de commentaire : `ffprobe -show_entries format_tags=comment`.
- Les logiciels d'IA se partagent la mémoire de la carte : en arrêter un avant d'en lancer un autre.
- Un plan d'ambiance sans personne reconnaissable : oui. Une personne précise : non, un modèle texte vers vidéo ne peut pas la reproduire. Un modèle qui part d'une image pèse plusieurs gigaoctets.
- Piloter l'interface depuis un agent : c'est une page Gradio. Pour qu'un champ prenne une valeur, la poser par le setter natif du champ puis envoyer les événements input, change et blur, sur la zone "Prompts" comme sur "Number of frames" ; le bouton "Generate" se clique ensuite par script.

## Un générateur en ligne (Gemini, par exemple)

Pour un plan où une personne précise doit apparaître, partir d'une image de départ (la personne seule dans le lieu) et d'un texte décrit dans recettes/clip-ia-au-format/texte-modele.txt. La génération se lance dans l'application du générateur ; le clip récupéré se remet au format vertical avec la recette clip-ia-au-format. Les conditions d'utilisation du générateur s'appliquent à ce qu'il produit.

## VoiceStudio, pour les voix

VoiceStudio (github.com/debpalash/VoiceStudio) fait de la synthèse vocale, du clonage de voix et de la transcription en local. Le logiciel est sous licence AGPL-3.0, et les modèles de voix ont chacun leur licence : certaines voix par défaut ne sont pas utilisables commercialement. Lire leur licence avant de publier, et ne cloner une voix qu'avec l'accord de la personne.
