/* Compteur et pastille de la série, portés de Remotion (dossier remotion du kit) dans
 * HyperFrames : mêmes calculs, mêmes éléments, mêmes styles que les composants Odometre, Eclat et
 * Pilule, pour que le rendu soit le même à l'image près. Chaque image se dessine à partir du seul temps (contrat de
 * HyperFrames) : compteur.html et pastille.html appellent ces fonctions dans l'événement hf-seek.
 * Tous les temps sont en secondes depuis la première image du calque, à 30 images par seconde. */
(function () {
  "use strict";
  var FPS = 30;
  // Les deux chartes du kit, mêmes couleurs que serie/serie.json (série) et kit/charte.json (prise de parole) :
  // à remplacer par les vôtres, comme dans remotion/src/charte.ts.
  var SERIE = { couleur_1: "#4ECDC4", couleur_2: "#FF6B6B", encre: "#1A1A2E", etiquette: "#6C5CE7", blanc: "#FFFFFF", creme: "#F5F5F0" };
  var PAROLE = { fond: "#15171C", accent: "#3EC6FF", tampon: "#E63946", papier: "#FAF7F0", blanc: "#FFFFFF" };
  var POPPINS = "'Poppins', sans-serif";
  // Avance des chiffres de Poppins ExtraBold, en millièmes de corps (lue dans la police) : chiffres proportionnels.
  var AVANCE_CHIFFRE = { "0": 657, "1": 387, "2": 569, "3": 610, "4": 691, "5": 655, "6": 635, "7": 523, "8": 653, "9": 606 };
  var FLOUS = [3, 6, 10, 15];

  // Une couleur se donne par son nom de charte (« couleur_1 », « accent »...) ou en hexadécimal.
  function couleur(c) {
    if (Object.prototype.hasOwnProperty.call(SERIE, c)) return SERIE[c];
    if (Object.prototype.hasOwnProperty.call(PAROLE, c)) return PAROLE[c];
    return c;
  }
  // Les angles des plans du kit sont ceux de l'ASS (\frz : positif = sens inverse des aiguilles d'une montre).
  function rotCss(frz) { return -frz; }
  // Le pop des pastilles de la charte (charte.py) : 40 % → 110 % en 110 ms, puis 100 % à 200 ms, en ligne droite.
  function popCharte(ms) {
    if (ms <= 0) return 0.4;
    if (ms < 110) return 0.4 + (0.7 * ms) / 110;
    if (ms < 200) return 1.1 - (0.1 * (ms - 110)) / 90;
    return 1;
  }
  function clamp01(x) { return Math.min(1, Math.max(0, x)); }
  // Sortie de cubique : rapide au départ, posée à l'arrivée.
  function sortieCubique(p) { return 1 - Math.pow(1 - clamp01(p), 3); }
  // Générateur pseudo-aléatoire stable (même graine, mêmes confettis à chaque rendu).
  function aleatoire(graine) {
    var s = graine >>> 0 || 1;
    return function () { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  }
  // Plus grande échelle du pop de la charte sur une fenêtre (une image) : couvre une ancienne pastille gravée.
  function popEnveloppe(ms, fenetre) {
    var b = ms + fenetre;
    if (b <= 110) return popCharte(b);
    if (ms >= 110) return popCharte(ms);
    return 1.1;
  }

  // Ressort de Remotion (spring, remotion 4.0.547) : même simulation, image par image, de 0 vers 1.
  function avance(anim, now, c, m, k) {
    var dt = Math.min(now - anim.lastTimestamp, 64);
    var v0 = -anim.velocity, x0 = anim.toValue - anim.current;
    var zeta = c / (2 * Math.sqrt(k * m)), omega0 = Math.sqrt(k / m), omega1 = omega0 * Math.sqrt(1 - zeta * zeta);
    var t = dt / 1000, sin1 = Math.sin(omega1 * t), cos1 = Math.cos(omega1 * t);
    var env = Math.exp(-zeta * omega0 * t);
    var frag = env * (sin1 * ((v0 + zeta * omega0 * x0) / omega1) + x0 * cos1);
    var posSous = anim.toValue - frag;
    var vitSous = zeta * omega0 * frag - env * (cos1 * (v0 + zeta * omega0 * x0) - omega1 * x0 * sin1);
    var envC = Math.exp(-omega0 * t);
    var posC = anim.toValue - envC * (x0 + (v0 + omega0 * x0) * t);
    var vitC = envC * (v0 * (t * omega0 - 1) + t * x0 * omega0 * omega0);
    return { toValue: anim.toValue, lastTimestamp: now, current: zeta < 1 ? posSous : posC, velocity: zeta < 1 ? vitSous : vitC };
  }
  function ressort(image, cfg) {
    var c = cfg.damping, m = cfg.mass, k = cfg.stiffness;
    var f = Math.max(0, image), anim = { lastTimestamp: 0, current: 0, toValue: 1, velocity: 0 };
    for (var i = 0; i <= Math.floor(f); i++) anim = avance(anim, (i / FPS) * 1000, c, m, k);
    if (f % 1 > 0) anim = avance(anim, (f / FPS) * 1000, c, m, k);
    return anim.current;
  }

  // Position d'une roue (en chiffres, sans modulo) : unités en continu, roues supérieures pendant la retenue.
  function positionRoue(v, rang) {
    if (rang === 0) return v;
    var p = Math.pow(10, rang), base = Math.floor(v / p), reste = (v - base * p) / p;
    return base + Math.min(1, Math.max(0, (reste - 0.9) / 0.1));
  }

  function nbChiffres(v) { return String(Math.round(Math.abs(v))).length; }

  // Roues de tête vides à l'instant t (une fraction pendant le glissement), pour centrer un nombre tenu avant de rouler : un
  // « 5 » qui attend de passer à « 60 » reste au milieu de la pastille, puis glisse à la place des unités en 0,2 s quand le
  // compteur part. Un palier de moins de 0,3 s ne compte pas : un compteur qui part tout de suite ne change pas.
  function rouesVides(etapes, t) {
    var m = etapes.filter(function (e) { return e.a !== e.de; }).map(function (e) {
      var d = e.duree > 0 ? e.duree : 0.2;
      return { t0: e.duree > 0 ? e.t : e.t - 0.2, d: d, de: e.de, a: e.a };
    });
    if (!m.length) return 0;
    var n = nbChiffres(m[m.length - 1].a);
    function palier(v, debut, fin) { return fin - debut >= 0.3 ? Math.max(0, n - nbChiffres(v)) : 0; }
    var paliers = [palier(m[0].de, 0, m[0].t0)], vides = paliers[0];
    m.forEach(function (e, j) { paliers.push(palier(e.a, e.t0 + e.d, j + 1 < m.length ? m[j + 1].t0 : Infinity)); });
    m.forEach(function (e, j) {
      if (t >= e.t0) vides = paliers[j] + (paliers[j + 1] - paliers[j]) * sortieCubique((t - e.t0) / Math.min(0.2, e.d));
    });
    return vides;
  }

  // Nombre à roues, comme un compteur kilométrique (composant Odometre) : la roue des unités tourne en continu, chaque
  // roue au-dessus n'avance que pendant la retenue ; flou vertical quand une roue tourne vite ; haut et bas estompés.
  // vides (facultatif) : roues de tête encore vides, dont la moitié de la largeur recentre le nombre (rouesVides).
  function odometre(o) {
    var chiffres = String(Math.round(Math.abs(o.final))).split(""), n = chiffres.length, h = o.size * 1.25, recul = 0;
    var largeurs = chiffres.map(function (c) { return ((AVANCE_CHIFFRE[c] !== undefined ? AVANCE_CHIFFRE[c] : 620) / 1000) * o.size; });
    var caches = chiffres.map(function (c, i) { return clamp01((o.vides || 0) - i); });
    caches.forEach(function (q, i) { recul += (q * largeurs[i]) / 2; });
    var html = '<div style="display: flex; align-items: center; height: ' + h + "px;" + (recul ? " transform: translateX(" + -recul + "px);" : "") + '">'
      + '<svg width="0" height="0" style="position: absolute;"><defs>';
    FLOUS.forEach(function (f) {
      html += '<filter id="odometre-flou-' + f + '" x="-10%" y="-40%" width="120%" height="180%"><feGaussianBlur stdDeviation="0 ' + f + '"></feGaussianBlur></filter>';
    });
    html += "</defs></svg>";
    chiffres.forEach(function (c, i) {
      var rang = n - 1 - i, brut = positionRoue(o.valeur, rang), pos = ((brut % 10) + 10) % 10;
      var tours = Math.abs(brut - positionRoue(o.precedente, rang));
      var largeur = largeurs[i];
      var presence = (rang === 0 ? 1 : Math.min(1, Math.max(0, brut))) * (1 - caches[i]);   // pas de zéro de tête
      var ecart = tours * h * 0.07;
      var flou = ecart < 1.5 ? null : FLOUS.reduce(function (a, b) { return Math.abs(b - ecart) < Math.abs(a - ecart) ? b : a; });
      html += '<div style="position: relative; width: ' + largeur + "px; height: " + h + "px; clip-path: inset(0 -45% 0 -45%);"
        + " -webkit-mask-image: linear-gradient(to bottom, transparent 0%, #000 16%, #000 84%, transparent 100%);"
        + " mask-image: linear-gradient(to bottom, transparent 0%, #000 16%, #000 84%, transparent 100%);"
        + " opacity: " + presence * (tours > 1 ? 0.8 : 1) + "; font-family: " + o.police + "; font-weight: " + o.poids
        + "; font-size: " + o.size + "px; color: " + o.couleur + ';">'
        + '<div style="position: absolute; left: 50%; top: 0px; transform: translate(-50%, ' + -(pos * h) + 'px);'
        + (flou ? " filter: url(#odometre-flou-" + flou + ");" : "") + '">';
      for (var d = 0; d < 11; d++) html += '<div style="height: ' + h + "px; line-height: " + h + 'px; text-align: center;">' + (d % 10) + "</div>";
      html += "</div></div>";
    });
    return html + "</div>";
  }

  // Pastille aux bouts ronds de la charte (composant Pilule) : ombre dure de 3 px, reflet facultatif (0 → 1).
  function pilule(largeur, hauteur, fond, reflet, contenu) {
    var html = '<div style="position: relative; width: ' + largeur + "px; height: " + hauteur + "px; border-radius: " + hauteur / 2
      + "px; background: " + fond + "; box-shadow: 3px 3px 0 rgba(0,0,0,0.31); display: flex; align-items: center; justify-content: center;\">"
      + contenu;
    if (reflet >= 0 && reflet <= 1) {
      html += '<div style="position: absolute; inset: 0px; border-radius: ' + hauteur / 2 + 'px; overflow: hidden;">'
        + '<div style="position: absolute; top: -10px; bottom: -10px; width: ' + hauteur * 0.85 + "px; left: " + (-hauteur + reflet * (largeur + 2 * hauteur))
        + 'px; background: linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.45) 50%, rgba(255,255,255,0) 100%); transform: skewX(-20deg);"></div></div>';
    }
    return html + "</div>";
  }

  // Éclat d'arrivée (composant Eclat) : un anneau qui s'ouvre et seize confettis, de 0 à 0,7 s après l'arrivée.
  function eclat(t, largeur, hauteur, couleurs, graine, portee) {
    if (t < 0 || t > 0.7) return "";
    portee = portee === undefined ? 150 : portee;
    var pa = clamp01(t / 0.42), rnd = aleatoire(graine), rx = largeur / 2, ry = hauteur / 2, n = 16, pieces = [];
    for (var i = 0; i < n; i++) {
      var a = (2 * Math.PI * i) / n + (rnd() - 0.5) * 0.35;
      var bord = (rx * ry) / Math.sqrt(Math.pow(ry * Math.cos(a), 2) + Math.pow(rx * Math.sin(a), 2));
      var loin = portee * (0.55 + 0.6 * rnd()), taille = 11 + 13 * rnd(), carre = rnd() > 0.55, tourne = (rnd() - 0.5) * 720;
      pieces.push({ a: a, bord: bord, loin: loin, taille: taille, carre: carre, tourne: tourne, couleur: couleurs[i % couleurs.length] });
    }
    var pv = clamp01(t / 0.62), av = sortieCubique(pv);
    var html = '<div style="position: absolute; left: 0px; top: 0px; width: 0px; height: 0px;">'
      + '<div style="position: absolute; left: ' + -rx + "px; top: " + -ry + "px; width: " + largeur + "px; height: " + hauteur
      + "px; border-radius: " + ry + "px; border: 7px solid white; box-sizing: border-box; transform: scale(" + (1 + 0.32 * sortieCubique(pa))
      + ", " + (1 + 0.5 * sortieCubique(pa)) + "); opacity: " + 0.85 * Math.pow(1 - pa, 1.4) + ';"></div>';
    pieces.forEach(function (p) {
      var d = p.bord + 10 + p.loin * av, x = Math.cos(p.a) * d, y = Math.sin(p.a) * d + 55 * pv * pv;
      var op = pv < 0.55 ? 1 : 1 - (pv - 0.55) / 0.45, s = 1 - 0.45 * pv;
      html += '<div style="position: absolute; left: ' + (x - p.taille / 2) + "px; top: " + (y - p.taille / 2) + "px; width: " + p.taille
        + "px; height: " + (p.carre ? p.taille * 0.62 : p.taille) + "px; border-radius: " + (p.carre ? "3px" : "50%") + "; background: "
        + p.couleur + "; opacity: " + op + "; transform: rotate(" + p.tourne * pv + "deg) scale(" + s + ');"></div>';
    });
    return html + "</div>";
  }

  function echapper(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  // Compteur de la série (composition CompteurSerie) : un nombre qui grimpe dans une pastille, un libellé dessous.
  function compteur(p, image) {
    var tau = image / FPS;
    function valeurA(t) {
      var v = p.etapes.length ? p.etapes[0].de : 0;
      p.etapes.forEach(function (e) {
        var d = e.duree > 0 ? e.duree : 0.2, t0 = e.duree > 0 ? e.t : e.t - 0.2;
        if (t >= t0) v = e.de + (e.a - e.de) * sortieCubique((t - t0) / d);
      });
      return v;
    }
    var valeur = valeurA(tau), final = p.etapes.length ? p.etapes[p.etapes.length - 1].a : 0;
    var arrivees = p.etapes.filter(function (e) { return e.a !== e.de; }).map(function (e) { return e.duree > 0 ? e.t + e.duree : e.t; });
    var passees = arrivees.filter(function (t) { return t <= tau + 1e-6; }), arrivee = passees.length ? passees[passees.length - 1] : undefined;
    var claque = arrivee === undefined ? 1 : 1.18 - 0.18 * ressort(image - Math.round(arrivee * FPS), { damping: 10, stiffness: 240, mass: 0.6 });
    var reflet = arrivee === undefined ? -1 : (tau - arrivee - 0.1) / 0.45;
    var k = clamp01((tau - p.fin) / Math.max(0.01, p.sortie)), echelleSortie = 1 - 0.45 * k * k, opacite = 1 - k * k;
    var ms = tau * 1000, fenetre = p.enveloppe * 1000;
    var sNombre = tau < 0 ? 0 : popEnveloppe(ms, fenetre) * echelleSortie;
    var msL = (tau - p.departLibelle) * 1000, sLibelle = msL < 0 ? 0 : popEnveloppe(msL, fenetre) * echelleSortie;
    var L = p.largeur + 2 * p.marge, H = p.hauteur + 2 * p.marge, Ll = p.largeurLibelle + 2 * p.marge, Hl = p.hauteurLibelle + 2 * p.marge;
    var html = '<div style="position: absolute; inset: 0px; width: 100%; height: 100%; display: flex; flex-direction: column; opacity: ' + opacite + ';">';
    if (arrivee !== undefined && p.eclat) {
      html += '<div style="position: absolute; left: ' + p.cx + "px; top: " + p.cy + "px; transform: rotate(" + rotCss(p.rot) + 'deg);">'
        + eclat(tau - arrivee, L, H, [SERIE.etiquette, SERIE.blanc, couleur(p.couleurLibelle), couleur(p.couleurNombre)], Math.round(final) + 11) + "</div>";
    }
    if (sLibelle > 0) {
      var lettres = "";
      p.libelle.split("").forEach(function (c, i) {
        var q = clamp01((tau - p.departLibelle - 0.05 - 0.014 * i) / 0.16);
        lettres += '<span style="display: inline-block; opacity: ' + q + "; transform: translateY(" + (1 - sortieCubique(q)) * 0.3 + 'em);">' + echapper(c) + "</span>";
      });
      html += '<div style="position: absolute; left: ' + p.cx + "px; top: " + p.cyLibelle + "px; transform: translate(-50%, -50%) rotate(" + rotCss(p.rotLibelle)
        + "deg) scale(" + sLibelle + ');">'
        + pilule(Ll, Hl, couleur(p.couleurLibelle), -1, '<div style="font-family: ' + POPPINS + "; font-weight: 800; font-size: " + p.sizeLibelle
          + "px; line-height: 1; color: " + SERIE.encre + '; white-space: pre; display: flex;">' + lettres + "</div>")
        + "</div>";
    }
    if (sNombre > 0) {
      html += '<div style="position: absolute; left: ' + p.cx + "px; top: " + p.cy + "px; transform: translate(-50%, -50%) rotate(" + rotCss(p.rot)
        + "deg) scale(" + sNombre + ');">'
        + pilule(L, H, couleur(p.couleurNombre), reflet, '<div style="transform: scale(' + claque + ');">'
          + odometre({ valeur: valeur, precedente: valeurA(tau - 1 / FPS), final: final, size: p.size, couleur: SERIE.encre, police: POPPINS, poids: 800,
            vides: rouesVides(p.etapes, tau) })
          + "</div>")
        + "</div>";
    }
    return html + "</div>";
  }

  // Mot qui pope de la série (composition PastilleSerie) : une ou plusieurs lignes, pastilles empilées et désaxées ;
  // un nombre dans une ligne peut rouler jusqu'à sa valeur, puis claquer, avec un éclat et un reflet à l'arrivée.
  function pastille(p, image) {
    var tau = image / FPS, n = p.lignes.length, y0 = p.cy - (p.pas * (n - 1)) / 2;
    var k = clamp01((tau - p.fin) / Math.max(0.01, p.sortie)), echelleSortie = 1 - 0.45 * k * k;
    var nb = p.nombre;
    function valeurA(t) { return nb ? nb.de + (nb.a - nb.de) * sortieCubique((t - nb.t) / Math.max(0.01, nb.duree)) : 0; }
    var arrivee = nb ? nb.t + nb.duree : undefined, arrive = arrivee !== undefined && tau >= arrivee;
    var claque = arrive ? 1.2 - 0.2 * ressort(image - Math.round(arrivee * FPS), { damping: 10, stiffness: 240, mass: 0.6 }) : 1;
    var html = '<div style="position: absolute; inset: 0px; width: 100%; height: 100%; display: flex; flex-direction: column; opacity: ' + (1 - k * k) + ';">';
    var texte = "font-family: " + POPPINS + "; font-weight: 800; font-size: " + p.size + "px; line-height: 1; color: " + SERIE.encre + "; white-space: pre;";
    p.lignes.forEach(function (l, i) {
      var ms = (tau - p.decalLigne * i) * 1000;
      if (ms < 0) return;
      var s = popEnveloppe(ms, p.enveloppe * 1000) * echelleSortie, r = i % 2 === 0 ? p.rot : -p.rot * 0.6;
      var L = l.largeur + 2 * p.marge, H = p.hauteur + 2 * p.marge, cy = Math.round(y0 + i * p.pas);
      var m = nb && nb.ligne === i ? /^(\D*)(\d+)(.*)$/.exec(l.texte) : null;
      if (m && arrive && p.eclat) {
        html += '<div style="position: absolute; left: ' + p.cx + "px; top: " + cy + "px; transform: rotate(" + rotCss(r) + 'deg);">'
          + eclat(tau - arrivee, L, H, [SERIE.etiquette, SERIE.blanc, SERIE.couleur_1, SERIE.couleur_2], nb ? nb.a + 3 : 3) + "</div>";
      }
      var contenu;
      if (m) {
        contenu = '<div style="display: flex; align-items: center;">'
          + (m[1] ? '<span style="' + texte + '">' + echapper(m[1]) + "</span>" : "")
          + '<div style="transform: scale(' + claque + ');">'
          + odometre({ valeur: valeurA(tau), final: nb ? nb.a : Number(m[2]), size: p.size, couleur: SERIE.encre, police: POPPINS, poids: 800, precedente: valeurA(tau - 1 / FPS) })
          + "</div>"
          + (m[3] ? '<span style="' + texte + '">' + echapper(m[3]) + "</span>" : "")
          + "</div>";
      } else {
        contenu = '<span style="' + texte + '">' + echapper(l.texte) + "</span>";
      }
      html += '<div style="position: absolute; left: ' + p.cx + "px; top: " + cy + "px; transform: translate(-50%, -50%) rotate(" + rotCss(r) + "deg) scale(" + s + ');">'
        + pilule(L, H, couleur(p.couleur), m && arrive ? (tau - arrivee - 0.1) / 0.45 : -1, contenu) + "</div>";
    });
    return html + "</div>";
  }

  window.Serie = { FPS: FPS, compteur: compteur, pastille: pastille, couleur: couleur, popCharte: popCharte, ressort: ressort };
})();
