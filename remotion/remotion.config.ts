// Réglages lus par la commande remotion (studio et rendu).
// outils/rendre.py passe lui-même le navigateur ; ce fichier sert surtout au studio.
import {Config} from '@remotion/cli/config';
import {existsSync} from 'fs';

const chrome = process.env.REMOTION_CHROME || ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find((p) => existsSync(p));
if (chrome) {
  // Chrome du système : la session ne peut pas télécharger le Chrome de Remotion (proxy)
  Config.setBrowserExecutable(chrome);
  Config.setChromeMode('chrome-for-testing');
}
Config.setVideoImageFormat('png');
