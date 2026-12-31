#!/usr/bin/env bash
# Prépare HyperFrames pour les calques du kit : paquets à la version épinglée (package.json),
# bibliothèques et polices copiées dans le projet, télémétrie coupée, Chrome du système.
# Usage : bash hyperframes/preparer.sh      (une fois par session, avant rendre.py ou effets.py)
set -e
ICI="$(cd "$(dirname "$0")" && pwd)"
cd "$ICI"
npm install --no-audit --no-fund --silent
mkdir -p projet/assets/lib projet/assets/fonts
cp node_modules/gsap/dist/gsap.min.js node_modules/three/build/three.min.js node_modules/p5.brush/dist/brush.js projet/assets/lib/
cp ../serie/polices/*.ttf projet/assets/fonts/
# polices des sept effets : Inter et Inter Display (prises d'une copie installée, setup.sh du kit les pose au besoin),
# Caveat pour l'écriture à la main des annotations (paquet npm épinglé, licence OFL)
for d in /usr/share/fonts/opentype/inter "$HOME/.fonts" "$HOME/models/inter"; do
  for f in InterDisplay-Black InterDisplay-ExtraBold InterDisplay-Bold Inter-ExtraBold Inter-Bold Inter-SemiBold Inter-Medium; do
    [ -s "projet/assets/fonts/$f.otf" ] || { s=$(find "$d" -name "$f.otf" 2>/dev/null | head -1); [ -n "$s" ] && cp "$s" projet/assets/fonts/ || true; }
  done
done
ls projet/assets/fonts/InterDisplay-Black.otf >/dev/null 2>&1 || echo "Inter Display absente : lancer d'abord bash kit/setup.sh (les effets prendront une police de secours)"
cp node_modules/@fontsource/caveat/files/caveat-latin-700-normal.woff2 projet/assets/fonts/Caveat-Bold.woff2
# pixelFX, les effets en gros pixels : récupéré au commit de pixelfx.json, vérifié, assemblé en un seul script. Sans lui, tout
# le reste marche ; seuls les types arcade et pixels de effets.py s'arrêtent.
python3 pixels.py installer || echo "pixelFX absent : les effets arcade et pixels ne marcheront pas dans cette session"
./node_modules/.bin/hyperframes telemetry disable >/dev/null 2>&1 || true
# une session ne télécharge pas le Chrome de HyperFrames : elle prend celui du système
if [ -z "$PUPPETEER_EXECUTABLE_PATH" ]; then
  for c in /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser; do
    if [ -x "$c" ]; then export PUPPETEER_EXECUTABLE_PATH="$c"; break; fi
  done
fi
./node_modules/.bin/hyperframes doctor 2>/dev/null | grep -E "Chrome|FFmpeg" || true
echo "HyperFrames prêt : python3 $ICI/rendre.py fin --sport foot ; python3 $ICI/effets.py plan.json"
