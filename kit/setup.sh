#!/bin/bash
# Prépare l'environnement de montage (une fois par session ou par machine).
# Usage : bash kit/setup.sh [dossier_modeles] [--whisper] [--oreilles] [--whisperx] [--rythme]
#   dossier_modeles : où ranger les modèles (par défaut ~/models)
#   --whisper       : ajoute Whisper turbo pour une seconde transcription de relecture (1 Go de plus)
#   --oreilles      : installe earshot et ses modèles d'écoute (outils/oreilles.py, 1,4 Go de plus)
#   --whisperx      : installe WhisperX pour caler les mots sur la voix (kit/caler_mots.py, 1,5 Go de plus,
#                     dans son propre environnement Python)
#   --rythme        : installe librosa, pour le tempo et les temps d'une musique (kit/rythme.py)
set -e
M=${1:-$HOME/models}
WHISPER=0; OREILLES=0; WHISPERX=0; RYTHME=0
for a in "${@:2}"; do case "$a" in --whisper) WHISPER=1 ;; --oreilles) OREILLES=1 ;; --whisperx) WHISPERX=1 ;; --rythme) RYTHME=1 ;; esac; done
mkdir -p "$M"
# Les paquets Python : versions exactes et empreintes (paquets.txt, à côté de ce script, refait par outils/verrou.py). paquets.py ne
# donne à pip que des lignes de cette liste : ce qui manque à la machine, et ce que les paquets en place demandent. Un paquet
# déjà là n'est remplacé que s'il ne convient pas (paquets.py dit quand), et tout fichier qui n'est pas dans la liste est refusé :
# une version piégée qui vient de paraître n'entre pas. Si paquets.py s'arrête sur un Python plus récent que la liste : l'ajouter
# à PYTHONS dans outils/verrou.py, relancer cet outil, puis ce script.
PAQUETS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/paquets.txt"
[ -s "$PAQUETS" ] && [ -s "${PAQUETS%.txt}.py" ] || { echo "paquets.txt ou paquets.py manque à côté de setup.sh : copier tout le dossier kit, pas seulement ses scripts." >&2; exit 1; }
python3 "${PAQUETS%.txt}.py" "$PAQUETS"
UA="Mozilla/5.0"
dl() { [ -s "$2" ] || curl -sSL -A "$UA" -o "$2" "$1"; }
# Transcription mot à mot : Parakeet TDT 0.6B v3 (NVIDIA, CC BY 4.0) au format sherpa-onnx, 650 Mo
if [ ! -d "$M/parakeet" ]; then
  dl https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2 "$M/parakeet.tar.bz2"
  tar xjf "$M/parakeet.tar.bz2" -C "$M" && mv "$M/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8" "$M/parakeet" && rm "$M/parakeet.tar.bz2"
fi
# Détourage des personnes (texte derrière la tête) : u2net_human_seg, publié avec rembg, 170 Mo
dl https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx "$M/u2net_human_seg.onnx"
# Relecture facultative : Whisper turbo au format sherpa-onnx
if [ "$WHISPER" = 1 ] && [ ! -d "$M/whisper-turbo" ]; then
  dl https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2 "$M/whisper.tar.bz2"
  tar xjf "$M/whisper.tar.bz2" -C "$M" && mv "$M/sherpa-onnx-whisper-turbo" "$M/whisper-turbo" && rm "$M/whisper.tar.bz2"
fi
# Police de l'habillage : Inter (licence OFL)
if [ ! -f /usr/share/fonts/opentype/inter/InterDisplay-Black.otf ] && ! fc-list | grep -qi "Inter Display"; then
  dl https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip "$M/inter.zip"
  mkdir -p "$M/inter" && unzip -qo "$M/inter.zip" -d "$M/inter" && mkdir -p ~/.fonts && find "$M/inter" -name "*.otf" -exec cp {} ~/.fonts/ \; && fc-cache -f >/dev/null
fi
KIT="$(cd "$(dirname "$0")" && pwd)"
SFX="${SFX_DIR:-$KIT/../sfx}"
[ -s "$SFX/sons.json" ] && echo "bruitages : $(ls "$SFX"/*.wav | wc -l) fichiers dans $SFX" || echo "bruitages absents : sons synthétisés à la place"
# Oreilles du kit (earshot) : écoute des bruitages et contrôle de leur synchro, outils/oreilles.py
if [ "$OREILLES" = 1 ]; then
  python3 "$KIT/../outils/oreilles.py" installer || echo "oreilles : installation incomplète (voir plus haut)"
fi
# Calage des mots (WhisperX) et rythme d'une musique (librosa), à côté de ce script
if [ "$WHISPERX" = 1 ]; then
  python3 "$KIT/caler_mots.py" installer || echo "WhisperX : installation incomplète (voir plus haut) ; les temps de Parakeet restent"
fi
if [ "$RYTHME" = 1 ]; then python3 "$KIT/rythme.py" installer || echo "librosa ne s'installe pas"; fi
ffmpeg -version | head -1
python3 -c "import sherpa_onnx, onnxruntime, cv2; print('python ok')"
echo "setup ok, modèles dans $M"
