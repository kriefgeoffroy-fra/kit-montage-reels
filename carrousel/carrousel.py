#!/usr/bin/env python3
"""Carrousel « texte fixe, téléphone vivant » : chaque page est une vidéo où seul l'écran du téléphone bouge.

    python3 carrousel.py plan.json SORTIE            # les pages (page-1.mp4...), la planche et le film qui les enchaîne
    python3 carrousel.py plan.json SORTIE --essai    # une photo par page, en quelques secondes
    python3 carrousel.py plan.json SORTIE --pages 2,3 [--sans-film] ; --film-seul refait le film avec les pages déjà là

Le plan (exemple complet : exemple/plan.json) :

    {"charte": "serie", "pages": [
      {"fond": "#BFE6B4", "encre": "#10291D",
       "blocs": [{"type": "intro", "texte": "Une feuille pique du nez."},
                 {"type": "citation", "texte": "« Elle a soif,|ou elle boude ? »"}],
       "telephone": {"video": "soif.mp4", "heure": "08:30"}}]}

Plan : charte, identite (ce que le carrousel y change), nom et logo (l'en-tête ; le logo est un fichier à côté du plan), vague, et
telephone pour les réglages communs à toutes les pages. Page : fond, encre, accent, nom, logo, blocs, telephone, sons, et duree
quand elle n'a pas de vidéo.
Blocs : intro, citation (avec son filet), titre, texte, note, pastille. « | » va à la ligne, *mot* prend la couleur d'accent,
_mot_ passe en maigre. Réglages d'un bloc : taille, largeur, ecart (avec le bloc d'avant), couleur, y (sa hauteur) ou bas (posé
en bas à gauche, dans le coin que laisse le téléphone).
Téléphone : video (ou image), debut, duree, largeur 470, x 788 (son milieu), haut 400, angle 3. heure : celle de la barre d'état
(sans elle, pas de barre ; [[0, "08:30"], [3.9, ""]] pour la changer en route). cadrage [0.5, 0.5] et zoom 1 : le point que l'on
garde d'une vidéo plus large que l'écran, et de combien on s'en approche. boucle : fondu (vers la première image) ou coupe. son :
garde celui de la vidéo. Sons d'une page : [["clochette", 1.2, 0.3]], des bruitages du kit (rôle, instant, volume).
"""
import argparse
import collections
import json
import os
import pathlib
import subprocess
import sys

import cv2
import numpy as np

ICI = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.normpath(os.path.join(ICI, '..', 'kit'))
SFX = os.path.normpath(os.path.join(ICI, '..', 'sfx'))
DEPOT = os.path.normpath(os.path.join(ICI, '..'))
FPS = 30


def reglages(fichier):
    try:
        return json.load(open(fichier, encoding='utf-8'))
    except (OSError, ValueError):
        return {}


# Les identités : celles du kit. « serie » prend les couleurs et le nom de serie/serie.json, en Poppins (rangée dans
# serie/polices) ; « parole », les couleurs de kit/charte.json, en Inter Display (posée par kit/setup.sh). Un plan change ce
# qu'il veut avec sa clé « identite » : police, fond, encre, accent, nom, logo.
SERIE = reglages(os.environ.get('SERIE_CHARTE') or os.path.join(DEPOT, 'serie', 'serie.json'))
PAROLE = reglages(os.environ.get('KIT_CHARTE') or os.path.join(KIT, 'charte.json'))


def couleur(charte, nom, defaut):
    return '#' + str(charte.get(nom, defaut)).lstrip('#').upper()


CHARTES = {
    'serie': {'police': "'Poppins K'", 'g_nom': 700, 'l_nom': '100%', 'g_titre': 800, 'l_titre': '100%', 'g_texte': 500, 'l_texte': '100%',
              'g_maigre': 500, 'fond': couleur(SERIE.get('couleurs', {}), 'couleur_1', '4ECDC4'),
              'encre': couleur(SERIE.get('couleurs', {}), 'encre', '1A1A2E'), 'accent': couleur(SERIE.get('couleurs', {}), 'blanc', 'FFFFFF'),
              'logo': None, 'nom': SERIE.get('nom_serie')},
    'parole': {'police': "'Inter Display'", 'g_nom': 700, 'l_nom': '100%', 'g_titre': 800, 'l_titre': '100%', 'g_texte': 500, 'l_texte': '100%',
               'g_maigre': 300, 'fond': couleur(PAROLE, 'fond', '15171C'), 'encre': couleur(PAROLE, 'texte', 'FFFFFF'),
               'accent': couleur(PAROLE, 'accent', '3EC6FF'), 'logo': None, 'nom': None},
}
TELEPHONE = {'largeur': 470, 'x': 788, 'haut': 400, 'angle': 3, 'forme': 402 / 874, 'debut': 0, 'boucle': 'fondu', 'cadrage': [.5, .5], 'zoom': 1}
VAGUE = {'y': 950, 'ampleur': 84, 'tours': .62, 'phase': .4, 'epaisseur': 34, 'couleur': '#FFFFFF', 'force': .28}
FONDU = 12            # images du fondu qui ramène au début
JUSTE = 'accurate_rnd+full_chroma_int+full_chroma_inp'      # sans ces options, ffmpeg assombrit l'image d'un niveau à la lecture
S = 2                 # l'écran se pose en double définition, puis se réduit : bords et textes de l'appli restent nets


def erreur(message):
    raise SystemExit('carrousel : ' + message)


def adresse(chemin):
    """L'adresse d'un fichier pour le navigateur, espaces et accents compris."""
    return pathlib.Path(chemin).resolve().as_uri()


# ---------------------------------------------------------------- le plan

def lire_plan(chemin):
    plan = json.load(open(chemin, encoding='utf-8'))
    base = os.path.dirname(os.path.abspath(chemin))
    if plan.get('charte', 'serie') not in CHARTES:
        erreur(f"charte inconnue : {plan['charte']} (il y a {', '.join(CHARTES)})")
    charte = {**CHARTES[plan.get('charte', 'serie')], **plan.get('identite', {})}
    n = len(plan['pages'])
    if not 2 <= n <= 10:
        print(f'attention : {n} page(s), un carrousel Instagram en prend de 2 à 10 (limite de son API)')
    pages = []
    for i, p in enumerate(plan['pages']):
        t = p.get('telephone')
        if t:
            t = {**TELEPHONE, **plan.get('telephone', {}), **t}
            for cle in ('video', 'image'):
                if t.get(cle):
                    t[cle] = os.path.join(base, os.path.expanduser(t[cle]))
                    if not os.path.exists(t[cle]):
                        erreur(f'page {i + 1} : {t[cle]} manque')
        v = plan.get('vague')
        logo = p.get('logo', plan.get('logo', charte['logo']))
        if logo:                                 # à côté du plan, comme les vidéos
            logo = os.path.join(base, os.path.expanduser(logo))
            if not os.path.exists(logo):
                erreur(f'page {i + 1} : le logo {logo} manque')
        pages.append({'rang': i, 'charte': charte, 'taille': plan.get('taille', [1080, 1350]), 'marge': plan.get('marge', 76),
                      'y': p.get('y', plan.get('y', 214)), 'fond': p.get('fond', charte['fond']), 'encre': p.get('encre', charte['encre']),
                      'accent': p.get('accent', charte['accent']), 'nom': p.get('nom', plan.get('nom', charte['nom'])),
                      'logo': adresse(logo) if logo else None, 'blocs': p.get('blocs', []), 'telephone': t,
                      'vague': {**VAGUE, **(v if isinstance(v, dict) else {})} if v else None, 'duree': p.get('duree', 5), 'sons': p.get('sons', [])})
    return pages


def horaire(heure):
    """L'heure de la barre d'état : « 08:30 », ou [[0, "08:30"], [3.9, ""]] quand elle change (l'écran verrouillé n'en a pas)."""
    return [] if heure is None else [(0, heure)] if isinstance(heure, str) else [tuple(x) for x in heure]


# ---------------------------------------------------------------- les calques fixes

def photographier(pages):
    """Chaque page une seule fois : le décor (texte compris), la forme de l'écran, la barre d'état dans ses deux couleurs."""
    from playwright.sync_api import sync_playwright
    soucis = []
    with sync_playwright() as pw:
        nav = pw.chromium.launch(args=['--force-color-profile=srgb', '--disable-lcd-text', '--allow-file-access-from-files'])
        for p in pages:
            l, h = p['taille']
            pg = nav.new_page(viewport={'width': l, 'height': h}, device_scale_factor=1)
            pg.goto(adresse(os.path.join(ICI, 'page.html')))
            env = {k: v for k, v in p.items() if k not in ('sons', 'duree')}
            pg.evaluate('P => { dessiner(P); return document.fonts.ready; }', env)
            pg.wait_for_function('[...document.images].every(i => i.complete)')
            p['mesures'] = pg.evaluate('P => dessiner(P)', env)      # les polices sont là : les mesures sont justes
            pg.wait_for_function('[...document.images].every(i => i.complete && i.naturalWidth)')

            def photo(classes, transparent=False):
                pg.evaluate('c => { document.documentElement.className = c; }', classes)
                brut = np.frombuffer(pg.screenshot(omit_background=transparent), np.uint8)
                return cv2.imdecode(brut, cv2.IMREAD_UNCHANGED if transparent else cv2.IMREAD_COLOR)

            p['decor'] = photo('')
            if p['telephone']:
                p['masque'] = cv2.cvtColor(photo('masque'), cv2.COLOR_BGR2GRAY)
                p['barres'] = []
                for t0, heure in horaire(p['telephone'].get('heure')):
                    pg.evaluate("h => { const s = document.querySelector('#barre span'); s.textContent = h; }", heure)
                    p['barres'].append((t0, photo('barre', True), photo('barre blanche', True)))
            soucis += [f"page {p['rang'] + 1}, {s}" for s in p['mesures']['soucis']]
            pg.close()
        nav.close()
    return soucis


# ---------------------------------------------------------------- l'écran du téléphone

def lire_image(t, taille):
    """Une image fixe, à la taille de l'écran (en double définition)."""
    l, h = taille
    im = cv2.imread(t['image'], cv2.IMREAD_COLOR)
    if im is None:
        erreur(f"{t['image']} ne se lit pas")
    k = max(l / im.shape[1], h / im.shape[0]) * t['zoom']
    im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    x, y = int((im.shape[1] - l) * t['cadrage'][0]), int((im.shape[0] - h) * t['cadrage'][1])
    return im[y:y + h, x:x + l]


def couler(cmd, taille):
    """Les images qu'écrit une commande ffmpeg, l'une après l'autre : jamais toute la vidéo en mémoire."""
    l, h = taille
    f = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        while len(brut := f.stdout.read(l * h * 3)) == l * h * 3:
            yield np.frombuffer(brut, np.uint8).reshape(h, l, 3)
    finally:                                     # on s'arrête parfois avant la fin de la vidéo : ffmpeg n'a pas fini
        f.kill()
        f.wait()


def lire_video(t, taille):
    """Les images de la vidéo, à la taille de l'écran (en double définition), 30 par seconde."""
    l, h = taille
    cx, cy = t['cadrage']
    filtre = (f"fps={FPS},scale={int(l * t['zoom'])}:{int(h * t['zoom'])}:force_original_aspect_ratio=increase:flags=lanczos+{JUSTE}:in_color_matrix=auto,"
              f'crop={l}:{h}:(iw-ow)*{cx}:(ih-oh)*{cy},format=bgr24')
    cmd = ['ffmpeg', '-v', 'error', '-ss', str(t['debut']), '-i', t['video']]
    if t.get('duree'):
        cmd += ['-t', str(t['duree'])]
    n = 0
    for n, im in enumerate(couler(cmd + ['-an', '-vf', filtre, '-f', 'rawvideo', '-'], taille), 1):
        yield im
    if not n:
        erreur(f"{t['video']} : aucune image à partir de {t['debut']} s")


def secondes(chemin):
    """La durée d'une vidéo : celle de son image, ou celle du fichier quand il ne la dit pas."""
    for quoi in (['-select_streams', 'v:0', '-show_entries', 'stream=duration'], ['-show_entries', 'format=duration']):
        r = subprocess.run(['ffprobe', '-v', 'error', *quoi, '-of', 'csv=p=0', chemin], capture_output=True, text=True).stdout.split()
        if r and r[0].strip(',') != 'N/A':
            return float(r[0].strip(','))
    erreur(f'{chemin} : durée illisible')


class Ecran:
    """Pose une image dans l'écran incliné, sans toucher à un seul pixel du reste de la page."""

    def __init__(self, p):
        self.p, m = p, p['masque']
        ys, xs = np.where(m > 0)
        haut, large = m.shape                     # le téléphone sort de la page : on ne garde que ce qui s'y voit
        self.x0, self.x1 = max(0, int(xs.min()) - 1), min(large, int(xs.max()) + 2)
        self.y0, self.y1 = max(0, int(ys.min()) - 1), min(haut, int(ys.max()) + 2)
        z = np.s_[self.y0:self.y1, self.x0:self.x1]
        c = np.array(p['mesures']['coins'], np.float32)
        self.l, self.h = [int(round(v * S / 2)) * 2 for v in (np.linalg.norm(c[1] - c[0]), np.linalg.norm(c[3] - c[0]))]
        vers = (c[[0, 1, 3]] - [self.x0, self.y0]) * S - .5
        self.M = cv2.getAffineTransform(np.array([[-.5, -.5], [self.l - .5, -.5], [-.5, self.h - .5]], np.float32), vers.astype(np.float32))
        self.taille = ((self.x1 - self.x0) * S, (self.y1 - self.y0) * S)
        a = m[z].astype(np.float32)[..., None] / 255
        self.a = cv2.merge([m[z]] * 3)
        self.fond = np.round(p['decor'][z].astype(np.float32) * (1 - a)).astype(np.uint8)
        self.z, self.barres, self.teinte = z, None, None
        if p.get('barres'):
            self.barres = [(t0, [(b[z][..., :3], cv2.merge([b[z][..., 3]] * 3)) for b in deux]) for t0, *deux in p['barres']]
            _, k = p['mesures']['barre']
            self.bande = np.s_[int(8 * k * S):int(50 * k * S), int(30 * k * S):-int(30 * k * S)]

    def poser(self, im, t=0):
        page = self.p['decor'].copy()
        e = cv2.resize(cv2.warpAffine(im, self.M, self.taille, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), None, fx=1 / S, fy=1 / S, interpolation=cv2.INTER_AREA)
        z = cv2.add(cv2.multiply(e, self.a, scale=1 / 255), self.fond)
        if self.barres:
            # la barre d'état passe au blanc sur une image sombre, comme sur un vrai téléphone, en un tiers de seconde
            clair = float(cv2.cvtColor(im[self.bande], cv2.COLOR_BGR2GRAY).mean()) > 120
            self.teinte = (0. if clair else 1.) if self.teinte is None else min(1, max(0, self.teinte + (-.1 if clair else .1)))
            deux = [b for t0, b in self.barres if t0 <= t + 1e-3][-1]
            for (b, a), f in zip(deux, (1 - self.teinte, self.teinte)):
                if f > 0:
                    af = cv2.convertScaleAbs(a, alpha=f)
                    z = cv2.add(cv2.multiply(z, cv2.bitwise_not(af), scale=1 / 255), cv2.multiply(b, af, scale=1 / 255))
        page[self.z] = z
        return page


def boucle(p):
    t = p['telephone']
    return bool(t and t.get('video') and t['boucle'] == 'fondu')


def images(p):
    """Toutes les images d'une page, dans l'ordre."""
    t = p['telephone']
    if not t:
        for _ in range(round(p['duree'] * FPS)):
            yield p['decor']
        return
    e = Ecran(p)
    if t.get('image'):
        une = e.poser(lire_image(t, (e.l, e.h)))
        for _ in range(round(p['duree'] * FPS)):
            yield une
        return
    # la vidéo tourne en boucle sur Instagram : les dernières images fondent vers la première, le raccord ne se voit pas. Elles
    # attendent donc dans une file, le temps de savoir si ce sont les dernières.
    premiere, file, i = None, collections.deque(), 0
    for im in lire_video(t, (e.l, e.h)):
        premiere = im if premiere is None else premiere
        file.append(im)
        if len(file) > (FONDU if boucle(p) else 0):
            yield e.poser(file.popleft(), i / FPS)
            i += 1
    for k, im in enumerate(file, 1):
        k /= len(file)
        yield e.poser(cv2.addWeighted(im, 1 - k, premiere, k, 0), i / FPS)
        i += 1


# ---------------------------------------------------------------- le son et le fichier

def son(p, duree, chemin):
    """Le son de la page : celui de la vidéo (mis à -14 LUFS), les bruitages du kit. Rend le fichier, ou None sans son."""
    t, wavs = p['telephone'] or {}, []
    if t.get('son') and t.get('video'):
        voix = chemin + '.voix.wav'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(t['debut']), '-i', t['video'], '-vn', '-af',
                        f'atrim=0:{duree},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={duree},'
                        f'afade=t=in:d=0.03,afade=t=out:st={duree - .05}:d=0.05', '-t', str(duree), voix], check=True)
        wavs.append(voix)
    if p['sons']:
        os.environ.setdefault('SFX_DIR', SFX)
        sys.path.insert(0, KIT)
        from vidlib import build_sfx_track, write_journal, write_wav
        journal, bruits = [], chemin + '.bruits.wav'
        piste = build_sfx_track([(x[1], x[0], x[2] if len(x) > 2 else .3) for x in p['sons']], duree, journal=journal)
        write_wav(bruits, piste[:int(duree * 48000)])
        write_journal(os.path.splitext(chemin)[0] + '.bruitages.json', journal, 'carrousel.py')
        wavs.append(bruits)
    if not wavs:
        return None
    sortie = chemin + '.son.wav'
    mixe = ['-filter_complex', f'amix=inputs={len(wavs)}:normalize=0:duration=longest,alimiter=limit=0.94:level=false'] if len(wavs) > 1 else ['-af', 'alimiter=limit=0.94:level=false']
    subprocess.run(['ffmpeg', '-y', '-v', 'error', *[a for w in wavs for a in ('-i', w)], *mixe, sortie], check=True)
    for w in wavs:
        os.remove(w)
    return sortie


def encoder(suite, taille, sortie, piste=None, crf=15):
    """Un MP4 prêt pour Instagram : H.264, 30 images par seconde, une image clé toutes les deux secondes (ce que Meta demande), sans trace de
    logiciel."""
    l, h = taille
    tmp = sortie + '.tmp.mp4'
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{l}x{h}', '-r', str(FPS), '-i', '-']
    if piste:
        cmd += ['-i', piste, '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-aac_pns', '0', '-aac_is', '0', '-flags:a', '+bitexact', '-shortest']
    cmd += ['-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium',
            '-crf', str(crf), '-profile:v', 'high', '-g', str(2 * FPS), '-keyint_min', str(2 * FPS), '-sc_threshold', '0', '-flags:v', '+cgop', '-maxrate', '20M', '-bufsize', '20M',
            '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv', '-map_metadata', '-1', tmp]
    f = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = 0
    for im in suite:
        f.stdin.write(cv2.cvtColor(im, cv2.COLOR_BGR2RGB).tobytes())
        n += 1
    f.stdin.close()
    if f.wait():
        erreur(f'encodage de {sortie}')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tmp, '-map', '0', '-c', 'copy', '-map_metadata', '-1', '-bsf:v', 'filter_units=remove_types=6',
                    '-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact', '-movflags', '+faststart', sortie], check=True)
    os.remove(tmp)
    return n


# ---------------------------------------------------------------- le film : les pages qui défilent

def relire(chemin, taille):
    """Les images d'une page déjà encodée, aux couleurs exactes (cv2 les rendrait un à trois niveaux plus sombres)."""
    return couler(['ffmpeg', '-v', 'error', '-i', chemin, '-an', '-vf', f'scale=in_color_matrix=bt709:in_range=tv:flags=bicubic+{JUSTE},format=bgr24',
                   '-f', 'rawvideo', '-'], taille)


def film(pages, fichiers, sortie, glisse=.55):
    """Les pages l'une après l'autre, comme sous le pouce : pour un réseau sans carrousel, et pour tout montrer d'un seul fichier.
    Une page se met à jouer quand elle commence à entrer, comme sur Instagram. Le fondu qui boucle une page ne sert plus ici : on
    passe à la suivante avant lui."""
    G = round(glisse * FPS)
    longs = [duree_images(f) - (FONDU if boucle(p) else 0) for p, f in zip(pages, fichiers)]
    departs = [sum(longs[:i]) - i * G for i in range(len(longs))]
    doux = lambda p: 4 * p ** 3 if p < .5 else 1 - (2 - 2 * p) ** 3 / 2

    def suite():
        lecteur, l = relire(fichiers[0], pages[0]['taille']), pages[0]['taille'][0]
        for i, n in enumerate(longs):
            for _ in range(n - (G if i else 0) - (G if i + 1 < len(longs) else 0)):
                yield next(lecteur)
            if i + 1 < len(longs):
                suivant = relire(fichiers[i + 1], pages[i + 1]['taille'])
                for k in range(G):
                    dx = round(l * doux((k + 1) / G))
                    yield np.hstack([next(lecteur)[:, dx:], next(suivant)[:, :dx]])
                lecteur = suivant

    # le son de chaque page, à l'instant où elle entre
    sonores = [(f, departs[i] / FPS) for i, f in enumerate(fichiers) if a_du_son(f)]
    piste = None
    if sonores:
        piste, total = sortie + '.son.wav', (departs[-1] + longs[-1]) / FPS
        filtres = [f'[{k}:a]adelay={int(round(d * 1000))}:all=1[a{k}]' for k, (_, d) in enumerate(sonores)]
        subprocess.run(['ffmpeg', '-y', '-v', 'error', *[x for f, _ in sonores for x in ('-i', f)], '-filter_complex',
                        ';'.join(filtres) + ';' + ''.join(f'[a{k}]' for k in range(len(sonores))) + f'amix=inputs={len(sonores)}:normalize=0:duration=longest,apad=whole_dur={total:.3f}[s]',
                        '-map', '[s]', '-t', f'{total:.3f}', '-ar', '48000', '-ac', '2', piste], check=True)
    n = encoder(suite(), pages[0]['taille'], sortie, piste, crf=17)
    if piste:
        os.remove(piste)
    return n


def a_du_son(chemin):
    return bool(subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', chemin], capture_output=True, text=True).stdout.strip())


def duree_images(chemin):
    return int(cv2.VideoCapture(chemin).get(cv2.CAP_PROP_FRAME_COUNT))


# ---------------------------------------------------------------- les contrôles

def immobile(p, chemin):
    """Ce qui bouge hors du téléphone, une fois la vidéo encodée : la part des pixels qui changent pour de bon (en %), au pire
    instant. La compression en touche toujours quelques-uns au bord des lettres ; un texte qui bouge en changerait cent fois plus."""
    hors = np.full(p['taille'][::-1], 255, np.uint8)
    if p['telephone']:
        hors[cv2.dilate(p['masque'], np.ones((41, 41), np.uint8)) > 0] = 0
    ref, pire = None, 0.
    for i, im in enumerate(relire(chemin, p['taille'])):
        if ref is None:
            ref = im
        elif i % 5 == 0:
            _, bouge = cv2.threshold(cv2.absdiff(im, ref).max(axis=2), 24, 255, cv2.THRESH_BINARY)
            pire = max(pire, 100 * cv2.countNonZero(cv2.bitwise_and(bouge, hors)) / cv2.countNonZero(hors))
    teinte = float(np.abs(ref[12:40, 300:600].reshape(-1, 3).mean(0) - p['decor'][12:40, 300:600].reshape(-1, 3).mean(0)).max())
    return pire, teinte


def planche(vues, chemin, largeur=430):
    ims = [cv2.resize(v, (largeur, int(v.shape[0] * largeur / v.shape[1])), interpolation=cv2.INTER_AREA) for v in vues]
    cv2.imwrite(chemin, np.hstack([np.pad(i, ((14, 14), (7, 7), (0, 0)), constant_values=255) for i in ims]), [cv2.IMWRITE_JPEG_QUALITY, 93])


def monter_film(pages, fichiers, sortie):
    f = os.path.join(sortie, 'film.mp4')
    n = film(pages, fichiers, f)
    print(f'film.mp4 : {n / FPS:.1f} s, {os.path.getsize(f) / 1e6:.1f} Mo')


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('plan')
    a.add_argument('sortie')
    a.add_argument('--essai', action='store_true', help='une photo par page, sans vidéo')
    a.add_argument('--a', type=float, default=.5, help="avec --essai : l'instant photographié, de 0 (début) à 1 (fin)")
    a.add_argument('--pages', help='1,3 : seulement ces pages')
    a.add_argument('--sans-film', action='store_true', help='les pages sans le film qui les enchaîne')
    a.add_argument('--film-seul', action='store_true', help='refait le film à partir des pages déjà là')
    o = a.parse_args()
    os.makedirs(o.sortie, exist_ok=True)
    toutes = lire_plan(o.plan)
    choix = [int(x) - 1 for x in o.pages.split(',')] if o.pages else range(len(toutes))
    pages = [toutes[i] for i in choix]
    if o.film_seul:
        monter_film(pages, [os.path.join(o.sortie, f"page-{p['rang'] + 1}.mp4") for p in pages], o.sortie)
        return
    soucis = photographier(pages)
    for s in soucis:
        print('À REVOIR :', s)

    if o.essai:
        vues = []
        for p in pages:
            t = p['telephone']
            if not t:
                vues.append(p['decor'])
                continue
            e = Ecran(p)
            if t.get('image'):
                vues.append(e.poser(lire_image(t, (e.l, e.h))))
                continue
            d = min(secondes(t['video']) - t['debut'], t.get('duree') or 1e9)
            quand = max(0, min(d - .1, d * o.a))
            vues.append(e.poser(next(lire_video(dict(t, debut=t['debut'] + quand, duree=.06), (e.l, e.h))), quand))
        for p, v in zip(pages, vues):
            cv2.imwrite(os.path.join(o.sortie, f"essai-{p['rang'] + 1}.png"), v, [cv2.IMWRITE_PNG_COMPRESSION, 3])
        planche(vues, os.path.join(o.sortie, 'planche-essai.jpg'))
        print('planche-essai.jpg')
        return

    fichiers, vues = [], []
    for p in pages:
        f = os.path.join(o.sortie, f"page-{p['rang'] + 1}.mp4")
        garde = []

        def suivre(suite):
            for i, im in enumerate(suite):
                if i == 0:
                    garde.append(im)
                yield im

        t = p['telephone'] or {}
        # le son se cale sur la longueur exacte de l'image : on la connaît avant de l'écrire
        if t.get('video') and (t.get('son') or p['sons']):
            d = secondes(t['video']) - t['debut']
            piste = son(p, round(min(d, t.get('duree') or d) * FPS) / FPS, f)
        else:
            piste = son(p, p['duree'], f) if p['sons'] else None
        n = encoder(suivre(images(p)), p['taille'], f, piste)
        if piste:
            os.remove(piste)
        pire, teinte = immobile(p, f)
        poids = os.path.getsize(f) / 1e6
        print(f"page-{p['rang'] + 1}.mp4 : {n / FPS:.1f} s, {poids:.1f} Mo, {'texte immobile' if pire < .3 else 'À REVOIR, le texte bouge'} ({pire:.2f} % de pixels retouchés par la compression), couleur du fond à {teinte:.1f}/255 près")
        if not 3 <= n / FPS <= 60:
            print('À REVOIR : une vidéo de carrousel dure de 3 à 60 secondes')
        fichiers.append(f)
        vues.append(garde[0])
    planche(vues, os.path.join(o.sortie, 'planche.jpg'))
    if len(pages) > 1 and not o.sans_film:
        monter_film(pages, fichiers, o.sortie)


if __name__ == '__main__':
    main()
