#!/usr/bin/env bash
# Prépare HyperFrames pour l'ouverture et la signature en vagues : paquets à la version épinglée (package.json),
# bibliothèques et polices de la série copiées dans le projet, télémétrie coupée, Chrome du système.
# Usage : bash hyperframes/preparer.sh      (une fois par session, avant rendre.py)
set -e
ICI="$(cd "$(dirname "$0")" && pwd)"
cd "$ICI"
npm install --no-audit --no-fund --silent
mkdir -p projet/assets/lib projet/assets/fonts
cp node_modules/gsap/dist/gsap.min.js node_modules/three/build/three.min.js projet/assets/lib/
cp ../serie/polices/*.ttf projet/assets/fonts/
./node_modules/.bin/hyperframes telemetry disable >/dev/null 2>&1 || true
# une session ne télécharge pas le Chrome de HyperFrames : elle prend celui du système
if [ -z "$PUPPETEER_EXECUTABLE_PATH" ]; then
  for c in /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser; do
    if [ -x "$c" ]; then export PUPPETEER_EXECUTABLE_PATH="$c"; break; fi
  done
fi
./node_modules/.bin/hyperframes doctor 2>/dev/null | grep -E "Chrome|FFmpeg" || true
echo "HyperFrames prêt : python3 $ICI/rendre.py fin --sport foot"
