# Licences des briques tierces

Le code du kit est sous licence MIT. Il ne recopie le code d'aucun autre projet : les modèles et logiciels ci-dessous sont téléchargés à leur source au moment de l'installation, et chacun garde sa licence. Seuls les polices et les bruitages sont rangés dans le dépôt, avec leur licence.

## Rangé dans le dépôt

| Élément | Licence | Où |
| --- | --- | --- |
| Polices Poppins et Anton | SIL Open Font License 1.1 | serie/polices (fichiers OFL-*.txt) |
| Police EMS Tech (Sheldon B. Michaels et Windell H. Oskay, d'après Architects Daughter de Kimberly Geswein) | SIL Open Font License 1.1 | hyperframes/polices-trait (fichier OFL-EMSTech.txt) |
| Bruitages | CC0 (domaine public), trouvés sur Openverse ou pris dans le dépôt Barty-Bart/motion-graphics, qui n'a gardé que des sons CC0 de Freesound et de Kenney ; foule-2, verre-1, clavier-1, clic-1, obturateur-1, feutre-1, vague-1, interrupteur-1, ping-1, rebond-1, buzzer-1, craie-1 à craie-3, bombe-1 et bombe-2 fabriqués par earshot (code MIT) ; neon-1, points-1, combo-1 à combo-4 et perdu-1 calculés pour le kit | sfx (auteurs et pages d'origine dans sfx/CREDITS.md) |

## Téléchargé à l'installation

| Élément | Rôle | Licence | Source |
| --- | --- | --- | --- |
| sherpa-onnx | moteur de transcription et de débruitage | Apache 2.0 | github.com/k2-fsa/sherpa-onnx |
| Parakeet TDT 0.6B v3 (NVIDIA) | transcription mot à mot | CC BY 4.0 : créditer NVIDIA | huggingface.co/nvidia/parakeet-tdt-0.6b-v3 |
| Whisper turbo (OpenAI), en option | transcription de relecture | MIT | github.com/openai/whisper |
| u2net_human_seg, publié avec rembg | détourage des personnes | rembg : MIT ; U-2-Net : Apache 2.0 | github.com/danielgatis/rembg |
| DPDFNet (Ceva) | voix nette dans un lieu bruyant | Apache 2.0 | github.com/ceva-ip/DPDFNet |
| GTCRN | réécoute des mots que le premier débruiteur efface | MIT | github.com/Xiaobin-Rong/gtcrn |
| Robust Video Matting, en option | détourage vidéo quand il y a du monde, suivi d'un joueur pour la palette télé, éclairage d'une vidéo tournée le soir | GPL-3.0 | github.com/PeterL1n/RobustVideoMatting |
| YuNet (Shiqi Yu, OpenCV Zoo), en option | repérage des visages à éclairer (kit/eclairer.py) | MIT | github.com/opencv/opencv_zoo |
| pixelFX (Patch) | effets en gros pixels (hyperframes/pixels.py) | MIT ; une partie de son code vient de Sprite Fusion (Hugo Duprez) et de Hollow Crown, sous licence MIT aussi. La police Patch Pixel de sa galerie n'est pas couverte, le kit ne la prend pas | github.com/patch-gg/pixelfx |
| Rapier (Dimforge), paquet npm @dimforge/rapier3d-compat | calcul des chocs de la pluie de ballons (hyperframes/physique.mjs) | Apache 2.0 | github.com/dimforge/rapier |
| p5.brush (Alejandro Campos Uribe) et simplex-noise (Jonas Wagner), paquets npm | grain de la craie et de la bombe de peinture (hyperframes/projet/craie.html) | MIT | github.com/acamposuribe/p5.brush, github.com/jwagner/simplex-noise.js |
| Police Inter | habillage des prises de parole, sept effets | SIL Open Font License 1.1 | github.com/rsms/inter |
| Police Caveat (paquet npm @fontsource/caveat) | écriture à la main des annotations (hyperframes) | SIL Open Font License 1.1 | github.com/googlefonts/caveat |
| Noto Color Emoji (police du système) | émoji des arrêts sur image | SIL Open Font License 1.1 | github.com/googlefonts/noto-emoji |
| earshot, en option (outils/oreilles.py) | écoute des bruitages, contrôle de synchro, sons fabriqués à partir de son catalogue | MIT ; les sons qu'il fabrique appartiennent à qui les rend | github.com/Leonxlnx/earshot |
| CLAP larger_clap_general (LAION), avec earshot | reconnaissance des sons | Apache 2.0 | huggingface.co/laion/larger_clap_general |
| AST, Audio Spectrogram Transformer publié par le MIT, avec earshot | étiquettes AudioSet | BSD 3-Clause | huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593 |
| PyTorch pour processeur, avec earshot | calcul des deux modèles d'écoute | BSD 3-Clause | pytorch.org |
| transformers et librosa, avec earshot | chargement des modèles, analyse du son | Apache 2.0 (transformers), ISC (librosa) | github.com/huggingface/transformers, github.com/librosa/librosa |
| WhisperX, en option (kit/caler_mots.py) | calage des mots sur la voix | BSD 2-Clause | github.com/m-bain/whisperX |
| wav2vec2-large-xlsr-53-french (Jonatas Grosman), avec WhisperX | modèle d'alignement du français | Apache 2.0 | huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-french |
| PyTorch et torchaudio pour processeur, avec WhisperX | calcul du modèle d'alignement | BSD 3-Clause (PyTorch), BSD 2-Clause (torchaudio) | pytorch.org |
| Modèles punkt de NLTK (Jan Strunk), avec WhisperX | découpe du texte en phrases avant le calage | aucune licence indiquée dans l'index de nltk_data ; le code de NLTK est sous Apache 2.0 | github.com/nltk/nltk_data |
| librosa, en option (kit/rythme.py) | tempo, temps et drop d'une musique | ISC | github.com/librosa/librosa |
| Playwright pour Python (Microsoft), en option (dossier carrousel) | photo des pages de carrousel, tournage d'une page web | Apache 2.0 ; le Chrome sans écran qu'il télécharge garde ses propres conditions | github.com/microsoft/playwright-python |

## Utilisé à côté, en option

| Élément | Rôle | Licence |
| --- | --- | --- |
| ffmpeg | décodage, filtres, encodage | LGPL ou GPL selon la compilation |
| Remotion | calques animés (dossier remotion) | Licence Remotion : gratuite pour un particulier, même en usage commercial, et pour une structure de trois personnes au plus ; payante au-delà ; les organismes publics et les établissements d'enseignement ont besoin d'un accord écrit de Remotion. Voir remotion.dev/docs/license. La licence change avec la version 5.0. |
| cinetic, en option (outils/cinetic.py) | films en code : lancement, teaser, motion design | MIT (github.com/Leonxlnx/cinetic). Depuis la version 3, le moteur de rendu est au choix ; seul le kit de la version 2, livré avec, rend avec Remotion (ligne ci-dessus). Les musiques et les sons de son catalogue ont leurs propres licences, à vérifier pour chaque fichier. |
| HyperFrames (HeyGen) | ouverture et signature en vagues, compteurs, pastilles, sept effets, animations, palette télé, gros pixels, pluie de ballons, craie et bombe (dossier hyperframes) | Apache 2.0. Installé par npm, à la version de hyperframes/package.json. Son rendu dans le nuage (HyperFrames Pro) est payant ; le kit ne s'en sert pas. |
| GSAP | animation des textes de l'ouverture et de la signature HyperFrames, courbes d'accélération des animations | Licence GSAP standard "No Charge" (Webflow) : gratuite, y compris en usage commercial ; un outil qui permet de créer des animations sans code, en concurrence avec Webflow, demande l'accord écrit de Webflow. Voir gsap.com/standard-license. |
| three.js | ballons en 3D de l'ouverture, de la signature et de la pluie de ballons, titre en éclat de verre | MIT |
| WanGP | génération de plans vidéo sur le PC | WanGP Non-Commercial Evaluation License : logiciel réservé à un usage non commercial, vidéos produites libres d'usage. Le kit ne fait que l'installer depuis github.com/deepbeepmeep/Wan2GP. |
| Wan 2.1 | modèle vidéo utilisé par WanGP | Apache 2.0 |
| VoiceStudio | voix par IA (synthèse, clonage) | AGPL-3.0 ; les modèles de voix ont leur propre licence, certains non commerciaux. Voir github.com/debpalash/VoiceStudio. |
| Skills officiels de Remotion | consignes pour l'agent | à installer depuis leur source (remotion.dev/docs/ai/skills) |

## Robust Video Matting

Son code est sous GPL-3.0. Le kit ne l'intègre pas : serie/derriere_rvm.py, hyperframes/suivi.py et kit/eclairer.py téléchargent le modèle ONNX publié par le projet et le font tourner avec onnxruntime. Si vous redistribuez le kit avec ce modèle, ou du code tiré de ce projet, vérifiez ce que la GPL vous demande.

## Recettes des animations

Les animations du dossier hyperframes reprennent, en les réécrivant pour HyperFrames, des idées de deux dépôts sous licence MIT : le graphique animé, le chiffre et le logo en particules, le contour qui se remplit, le texte élastique et la loupe de verre (charlie947/motion-graphics-skills) ; les textes qui montent de sous un masque, le décodage, le surlignage, les transitions et l'écran partagé (notedit/happy-skills, skill gsap-animation). Aucun passage de ces dépôts n'est copié. Chacun garde sa licence et sa mention de copyright, dans son fichier LICENSE.

La palette télé (hyperframes/palette.py, suivi.py et projet/palette.html) part d'une idée de lemomo-ai/lemo-opuscar, le style "Sports Telestrator" : l'action qui s'arrête et que des traits expliquent. Ce dépôt a trois licences : son code est sous MIT, ses fiches sous CC BY-NC 4.0 (pas d'usage commercial), ses films sous CC BY 4.0. Rien n'en est copié ici, ni code, ni texte, ni image.

## Méthode des accroches

La section "Accroches" de skills/montage-reels/SKILL.md reprend en français, en les réécrivant, des idées de trois dépôts sous licence MIT : les critères d'une accroche et les familles avec leurs pièges (Jakeschincariol/instagram-agent-skill), les trois couches et le choix entre plusieurs familles (vyralcontent/content-skills, skill viral-hooks), la première image qui bouge et le contrôle des images à 0,5 et 3 secondes (Ootto-AI/claude-virality-skill). Leur licence :

Copyright (c) 2026 Jake Schincariol
Copyright (c) 2026 Vyral
Copyright (c) 2026 Ootto

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
