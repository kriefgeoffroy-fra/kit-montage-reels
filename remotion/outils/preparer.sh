#!/bin/bash
# Prépare le kit Remotion : paquets npm (versions verrouillées) et polices de la série dans public/polices.
# Usage : bash outils/preparer.sh   (depuis n'importe où ; une fois par session)
set -e
ICI="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ICI"
[ -d node_modules/remotion ] || npm ci --no-audit --no-fund --loglevel=error
POLICES="$ICI/../serie/polices"          # polices de la série, dossier serie/polices du kit
mkdir -p public/polices
if [ -d "$POLICES" ]; then
  cp "$POLICES"/*.ttf public/polices/
  echo "polices de la série : $(ls public/polices | wc -l) fichiers"
else
  echo "polices de la série absentes ($POLICES) : seules les compositions à la charte selfie se rendent"
fi
CHROME="${REMOTION_CHROME:-$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)}"
[ -n "$CHROME" ] && echo "navigateur : $CHROME" || echo "aucun Chrome trouvé : Remotion essaiera de télécharger le sien (souvent refusé par le proxy)"
npx remotion --version 2>/dev/null | tail -1
