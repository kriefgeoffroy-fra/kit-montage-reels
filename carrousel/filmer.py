#!/usr/bin/env python3
"""Filme une page web, une appli ou une maquette, image par image : la vidéo qui joue dans le téléphone d'une page de carrousel.

L'horloge du navigateur est tenue (temps virtuel de Chrome) : entre deux images, la page n'avance que du temps d'une image.
Animations, minuteries, date et heure de la page suivent, quelle que soit la vitesse de la machine : pas une saccade, et deux
passages donnent la même vidéo à l'œil (écart moyen de 57 dB au moins à l'essai).

Une scène est un petit script :

    from filmer import Tournage
    with Tournage('DOSSIER_DE_LA_PAGE', 'accueil.mp4', heure='2027-05-12T08:30') as t:
        t.ouvrir('/')                      # l'adresse, dans le dossier servi (ou une adresse complète)
        t.passer(2)                        # deux secondes hors caméra (la page se charge)
        t.filmer(1.2)                      # 1,2 seconde filmée
        t.toucher('#onglets a')            # un doigt se pose, touche, se lève
        t.defiler(None, 900, 1.4)          # la page défile de 900 points en 1,4 seconde
        t.marquer('touche')                # note l'instant, pour poser un bruitage dessus (accueil.reperes.json)

Taille par défaut : 402 x 874 points en densité 3, l'écran d'un téléphone récent. La page connaît la place de l'îlot et de la
barre du bas (marges de sécurité). L'heure, le réseau et la batterie ne sont pas filmés : carrousel.py les dessine.
"""
import base64
import functools
import glob
import http.server
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

# Le navigateur sans écran de Playwright : le seul qui rende une image à la demande (HeadlessExperimental.beginFrame). Là où
# Playwright l'a posé : le dossier de sa variable d'environnement, sinon celui de chaque système.
NAVIGATEURS = (os.environ.get('PLAYWRIGHT_BROWSERS_PATH'), '~/.cache/ms-playwright', '~/AppData/Local/ms-playwright')
REGLAGES = ['--enable-begin-frame-control', '--run-all-compositor-stages-before-draw', '--disable-new-content-rendering-timeout',
            '--disable-threaded-animation', '--disable-threaded-scrolling', '--disable-checker-imaging',
            '--force-color-profile=srgb', '--disable-lcd-text', '--hide-scrollbars']


def coque():
    for dossier in filter(None, NAVIGATEURS):
        trouves = [c for nom in ('chrome-headless-shell', 'headless_shell', 'chrome-headless-shell.exe', 'headless_shell.exe')
                   for c in glob.glob(os.path.join(os.path.expanduser(dossier), 'chromium_headless_shell-*', '*', nom))]
        if trouves:                              # le plus récent, s'il y en a plusieurs
            return max(trouves, key=lambda c: int(re.search(r'headless_shell-(\d+)', c).group(1)))
    raise SystemExit('Chrome sans écran introuvable : python3 -m playwright install chromium')


def doigt(p):
    """Le défilement d'un doigt : part vite, se pose doucement."""
    return 1 - (1 - p) ** 3.2


def doux(p):
    """Départ et arrivée en douceur."""
    return p * p * p * (p * (p * 6 - 15) + 10)


# Pose ou lève le doigt sur ce qui se trouve au point (x, y) ; levé là où il s'est posé, c'est un clic.
GESTE = """(() => {
  const sorte = %s, x = %f, y = %f, cible = sorte === 'pointerdown' ? document.elementFromPoint(x, y) : window.__doigt;
  if (!cible) return false;
  const o = { bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, pointerId: 1, pointerType: 'touch', isPrimary: true, button: 0, buttons: sorte === 'pointerdown' ? 1 : 0 };
  cible.dispatchEvent(new PointerEvent(sorte, o));
  window.__doigt = sorte === 'pointerdown' ? cible : null;
  if (sorte === 'pointerup') cible.dispatchEvent(new MouseEvent('click', { ...o, detail: 1, view: window }));
  return true;
})()"""

# Au doigt, un téléphone n'entoure pas l'élément choisi : l'anneau du clavier n'a rien à faire dans le film
SANS_ANNEAU = """document.addEventListener('DOMContentLoaded', () => { const s = new CSSStyleSheet();
  s.replaceSync(':focus, :focus-visible { outline: none !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; });"""

# Le hasard d'une page (une étincelle, une note qui passe) tiré toujours pareil d'un passage à l'autre
HASARD = """(() => { let g = 20261226; Math.random = () => { g = (g + 0x6D2B79F5) | 0; let t = Math.imul(g ^ (g >>> 15), 1 | g);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })();"""

COURBES = {'doigt': doigt, 'doux': doux, 'droit': lambda p: p}


class Tournage:
    def __init__(self, page, sortie, heure=None, largeur=402, hauteur=874, densite=3, fps=30, haut=59, bas=34, avant='', api=None,
                 sombre=False, fuseau=None, doigts=True):
        """page : un dossier à servir, ou None pour une adresse complète. heure : AAAA-MM-JJTHH:MM, l'heure que lit la page.
        avant : du JavaScript lancé avant la page. api(methode, chemin, corps) : rend un objet pour répondre à un appel au
        serveur que le dossier ne contient pas, ou None (404). fuseau : celui de la page, et de heure (None : celui de la
        machine). doigts : montre le doigt qui touche."""
        self.sortie, self.fps, self.densite, self.l, self.h, self.doigts = sortie, fps, densite, largeur, hauteur, doigts
        self.reperes, self.n, self.touches, self.derniere, self.ecrit = [], 0, [], None, None
        self.erreurs = []
        self.base = self._servir(page, api) if page else ''
        self.pw = sync_playwright().start()
        # La densité se donne au navigateur, pas au contexte : une densité seulement imitée donne des photos en densité 1
        self.nav = self.pw.chromium.launch(executable_path=coque(), args=REGLAGES + [f'--force-device-scale-factor={densite}', f'--window-size={largeur},{hauteur}'])
        self.ctx = self.nav.new_context(no_viewport=True, has_touch=True, locale='fr-FR', timezone_id=fuseau, color_scheme='dark' if sombre else 'light')
        self.ctx.add_init_script(HASARD + SANS_ANNEAU + avant)
        self.p = self.ctx.new_page()
        self.p.on('pageerror', lambda e: self.erreurs.append(str(e)[:300]))
        self.cdp = self.ctx.new_cdp_session(self.p)
        self.cdp.send('Emulation.setDeviceMetricsOverride', {'width': largeur, 'height': hauteur, 'deviceScaleFactor': 0, 'mobile': True})
        self.cdp.send('Emulation.setSafeAreaInsetsOverride', {'insets': {'top': haut, 'topMax': haut, 'bottom': bas, 'bottomMax': bas, 'left': 0, 'right': 0}})
        self.fini = False
        self.cdp.on('Emulation.virtualTimeBudgetExpired', lambda e: setattr(self, 'fini', True))
        depart = time.time()
        if heure:
            quand = datetime.fromisoformat(heure)
            if fuseau:
                from zoneinfo import ZoneInfo
                quand = quand.replace(tzinfo=ZoneInfo(fuseau))
            depart = quand.timestamp()
        r = self.cdp.send('Emulation.setVirtualTimePolicy', {'policy': 'pause', 'initialVirtualTime': depart})
        self.tic = r['virtualTimeTicksBase']

    def _servir(self, dossier, api):
        class Service(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _api(self, methode):
                n = int(self.headers.get('Content-Length') or 0)
                corps = self.rfile.read(n) if n else b''
                r = api(methode, self.path, corps) if api else None
                if r is None:
                    return False
                d = json.dumps(r, ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(d)))
                self.end_headers()
                self.wfile.write(d)
                return True

            def do_POST(self):
                if not self._api('POST'):
                    self.send_error(404)

            def do_GET(self):
                if not self._api('GET'):
                    super().do_GET()

        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Service, directory=os.path.abspath(dossier)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return f'http://127.0.0.1:{self.srv.server_address[1]}'

    # ---------------------------------------------------------------- le temps

    def _image(self, photo):
        """Avance la page d'une image ; rend la photo de l'écran (None si photo est faux)."""
        ms = 1000 / self.fps
        self.fini = False
        self.cdp.send('Emulation.setVirtualTimePolicy', {'policy': 'pauseIfNetworkFetchesPending', 'budget': ms})
        fin = time.time() + 15
        while not self.fini:
            self.cdp.send('Runtime.evaluate', {'expression': '0'})   # laisse arriver l'avis de fin
            if time.time() > fin:
                raise SystemExit('la page ne rend plus la main (une requête qui ne finit pas ?)')
        self.tic += ms
        a = {'frameTimeTicks': self.tic, 'interval': ms}
        if photo:
            a['screenshot'] = {'format': 'jpeg', 'quality': 96}
        r = self.cdp.send('HeadlessExperimental.beginFrame', a)
        if not photo:
            return None
        if 'screenshotData' in r:
            self.derniere = cv2.imdecode(np.frombuffer(base64.b64decode(r['screenshotData']), np.uint8), cv2.IMREAD_COLOR)
        return self.derniere

    @property
    def t(self):
        """L'instant de la vidéo, en secondes."""
        return self.n / self.fps

    def passer(self, secondes):
        """Le temps passe hors caméra."""
        for _ in range(round(secondes * self.fps)):
            self._image(False)

    def filmer(self, secondes, chaque=None):
        """Filme. chaque(p) : appelé avant chaque image, p va de 0 à 1."""
        n = max(1, round(secondes * self.fps))
        for i in range(n):
            if chaque:
                chaque((i + 1) / n)
            im = self._image(True)
            if im is None:                       # rien de peint encore : on attend, sans écrire de noir
                continue
            self._ecrire(self._doigts(im))

    def _ecrire(self, im):
        if self.ecrit is None:
            h, l = im.shape[0] // 2 * 2, im.shape[1] // 2 * 2
            self.taille = (l, h)
            self.ecrit = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{l}x{h}', '-r', str(self.fps),
                                           '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv444p', '-c:v', 'libx264', '-preset', 'veryfast',
                                           '-crf', '8', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
                                           '-map_metadata', '-1', self.sortie], stdin=subprocess.PIPE)
        self.ecrit.stdin.write(cv2.cvtColor(im[:self.taille[1], :self.taille[0]], cv2.COLOR_BGR2RGB).tobytes())
        self.n += 1

    def _doigts(self, im):
        """Un disque doux là où le doigt se pose : on comprend ce qui est touché."""
        if not self.doigts or not self.touches:
            return im
        im = im.copy()
        for x, y, t0, t1 in self.touches:
            a = min(1, (self.t - t0) / 0.10) * min(1, max(0, (t1 - self.t) / 0.16))
            if a <= 0:
                continue
            r = (25 - 4 * min(1, (self.t - t0) / 0.14)) * self.densite
            c, R = (x * self.densite, y * self.densite), int(r + 6)
            x0, y0 = max(0, int(c[0]) - R), max(0, int(c[1]) - R)
            z = im[y0:int(c[1]) + R, x0:int(c[0]) + R]
            if not z.size:
                continue
            m = np.zeros(z.shape[:2], np.uint8)
            cv2.circle(m, (int((c[0] - x0) * 16), int((c[1] - y0) * 16)), int(r * 16), 255, -1, cv2.LINE_AA, 4)
            b = np.zeros(z.shape[:2], np.uint8)
            cv2.circle(b, (int((c[0] - x0) * 16), int((c[1] - y0) * 16)), int(r * 16), 255, max(2, int(1.6 * self.densite)), cv2.LINE_AA, 4)
            for masque, couleur, force in ((m, (40, 34, 30), 0.30), (b, (255, 255, 255), 0.85)):
                k = (masque.astype(np.float32) * (a * force / 255))[..., None]
                z[:] = np.clip(z * (1 - k) + np.array(couleur, np.float32) * k + 0.5, 0, 255).astype(np.uint8)
        self.touches = [q for q in self.touches if q[3] > self.t]
        return im

    # ---------------------------------------------------------------- les gestes

    def ouvrir(self, adresse='/'):
        self.cdp.send('Page.navigate', {'url': adresse if '://' in adresse else self.base + adresse})

    def js(self, code):
        """Du JavaScript dans la page. Un code qui commence par « () => » est appelé ; la valeur rendue revient."""
        r = self.cdp.send('Runtime.evaluate', {'expression': f'({code})()' if code.startswith('() =>') else code, 'returnByValue': True})
        if 'exceptionDetails' in r:
            raise SystemExit('JavaScript : ' + json.dumps(r['exceptionDetails'], ensure_ascii=False)[:600])
        return r['result'].get('value')

    def centre(self, cible):
        if not isinstance(cible, str):
            return cible
        b = self.js('() => { const e = [...document.querySelectorAll(%s)].find(e => { const r = e.getBoundingClientRect(); return r.width && r.height; }); '
                    'if (!e) return null; const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }' % json.dumps(cible))
        if not b:
            raise SystemExit(f'rien à toucher : {cible}')
        return b

    def toucher(self, cible, appui=0.13, filme=True):
        """Le doigt se pose, appuie, se lève. cible : un sélecteur, ou (x, y) en points. appui : durée, en secondes."""
        x, y = self.centre(cible)
        avance = self.filmer if filme else self.passer
        if filme and self.doigts:
            self.touches.append((x, y, self.t, self.t + 0.13 + appui + 0.16))
            self.filmer(0.13)
        # Des évènements fabriqués dans la page : ceux du navigateur attendent une image pour rendre la main, et tout se bloquerait
        self.js(GESTE % ("'pointerdown'", x, y))
        avance(appui)
        self.js(GESTE % ("'pointerup'", x, y))
        avance(1 / self.fps)

    def defiler(self, cible, de, secondes, courbe='doigt', sens='y', filme=True):
        """Fait défiler la page (cible None) ou une zone, de tant de points. sens : 'y' ou 'x'."""
        quoi = f'document.querySelector({json.dumps(cible)})' if cible else 'document.scrollingElement'
        cote = 'scrollTop' if sens == 'y' else 'scrollLeft'
        depart = self.js(f'() => {{ const e = {quoi}; e.style.scrollBehavior = "auto"; e.style.scrollSnapType = "none"; return e.{cote}; }}')
        f = COURBES[courbe]
        poser = lambda p: self.js(f'{quoi}.{cote} = {depart + de * f(p):.2f}; 0')
        if filme:
            self.filmer(secondes, poser)
        else:
            poser(1)
            self.passer(secondes)

    def marquer(self, nom):
        self.reperes.append({'t': round(self.t, 3), 'nom': nom})

    def photo(self, chemin):
        """L'écran tel qu'il est, en PNG, sans avancer la vidéo (pour préparer une scène)."""
        im = self._image(True)
        if im is not None:
            cv2.imwrite(chemin, im, [cv2.IMWRITE_PNG_COMPRESSION, 3])

    # ---------------------------------------------------------------- la fin

    def __enter__(self):
        return self

    def __exit__(self, sorte, *a):
        if self.ecrit:
            self.ecrit.stdin.close()
            self.ecrit.wait()
            with open(os.path.splitext(self.sortie)[0] + '.reperes.json', 'w', encoding='utf-8') as f:
                json.dump({'duree': round(self.t, 3), 'reperes': self.reperes}, f, ensure_ascii=False, indent=1)
        try:
            self.nav.close()
            self.pw.stop()
        except Exception:   # le navigateur est déjà parti
            pass
        if sorte is None:
            print(f'{self.sortie} : {self.t:.1f} s, {self.n} images' + (f' ; erreurs de la page : {self.erreurs[:4]}' if self.erreurs else ''))
