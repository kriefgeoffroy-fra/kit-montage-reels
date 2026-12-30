/* Le calque en gros pixels du kit : les effets de pixelFX (assets/lib/pixelfx.js, fabriqué par pixels.py au commit épinglé),
   et ce qu'il faut autour pour une vidéo de sport : le nom d'une figure, des points qui filent vers un score, un combo perdu.
   Tout est fonction du temps. Une simulation avance par pas de 1/120 s depuis son départ, toujours les mêmes : une image
   demandée dans le désordre est identique à la même image rendue à la suite.
   Coordonnées des éléments : en pixels de l'image (1080 x 1920). En dedans, un « gros pixel » en vaut PX. */
(function () {
  "use strict";
  var X = window.PixelFX, K = X.core, UI = X.ui, BLANC = K.WHITE, PX = 4;
  function borne(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function part(t, a, b) { return borne((t - a) / Math.max(1e-6, b - a), 0, 1); }

  // --- les capitales accentuées, que la police de pixelFX n'a pas : la lettre se tasse d'une ligne pour laisser l'accent
  var ACCENTS = {
    "É": "...#.|..#..|#####|#....|####.|#....|#####", "È": ".#...|..#..|#####|#....|####.|#....|#####",
    "Ê": "..#..|.#.#.|#####|#....|####.|#....|#####", "Ë": ".#.#.|.....|#####|#....|####.|#....|#####",
    "À": ".#...|..#..|.###.|#...#|#####|#...#|#...#", "Â": "..#..|.#.#.|.###.|#...#|#####|#...#|#...#",
    "Ç": ".###.|#...#|#....|#....|#...#|.###.|..#..", "Î": ".#.|#.#|...|###|.#.|.#.|###", "Ï": "#.#|...|###|.#.|.#.|.#.|###",
    "Ô": "..#..|.#.#.|.###.|#...#|#...#|#...#|.###.", "Û": "..#..|.#.#.|#...#|#...#|#...#|#...#|.###.",
    "Ù": ".#...|..#..|#...#|#...#|#...#|#...#|.###.", "Œ": ".####|#.#..|#.#..|#.##.|#.#..|#.#..|.####"
  };
  Object.keys(ACCENTS).forEach(function (c) {
    var l = ACCENTS[c].split("|");
    K.FONTS.big.glyphs[c] = { w: l[0].length, rows: l.map(function (r) { return Array.from(r).map(function (q) { return q === "#"; }); }) };
  });
  function propre(s, petite) {
    s = String(s === undefined ? "" : s).replace(/[\u2018\u2019]/g, "'").toUpperCase();
    return petite ? s.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : s;
  }

  // --- couleurs : une couleur de la charte devient une rampe de huit marches, du sombre au blanc ; ou une rampe de pixelFX par son nom
  function rampe(c) {
    if (Array.isArray(c)) return c;
    if (K.PAL[c]) return K.PAL[c];
    var b = K.hex(c), n = K.hex("#0b0f18");
    return [K.mix(n, b, 0.10), K.mix(n, b, 0.30), K.mix(n, b, 0.52), K.mix(n, b, 0.78), b, K.mix(b, BLANC, 0.40), K.mix(b, BLANC, 0.76), BLANC].map(K.toHex);
  }
  function couleurs(c) { return K.fit(rampe(c), 8); }

  // --- un mot : posé au centre (cx) ou à gauche (x0), sur sa ligne de base ; geste(i) donne le mouvement de chaque lettre
  function mot(p, texte, o) {
    var s = UI.spell(propre(texte)), k = o.k, x0 = o.x0 !== undefined ? o.x0 : o.cx - s.w * k / 2, C = o.C, items = [];
    s.letters.forEach(function (L, i) {
      if (!L.g) return;
      var m = o.geste ? o.geste(i, s.letters.length) : {};
      if (!m) return;
      var sx = k * (m.sx || 1), sy = k * (m.sy || 1), larg = L.w * k;
      items.push({ g: L.g, x: Math.round(x0 + L.x * k + (m.dx || 0) + (larg - L.w * sx) / 2), y: Math.round(o.base - 7 * sy + (m.dy || 0)),
                   sx: sx, sy: sy, slant: o.penche || 0, flash: m.flash || 0, a: m.a === undefined ? 1 : m.a });
    });
    UI.drawWord(p, items, { fill: [C[4], C[5], C[6], C[7]], edge: BLANC, under: C[3], outline: o.contour, ow: k > 2 ? 2 : 1, shadow: o.ombre,
                            shine: o.reflet === undefined ? null : o.reflet, shineY: o.base - 7 * k, glint: C[6] });
    return { x0: x0, w: s.w * k };
  }
  function largeur(texte) { return UI.spell(propre(texte)).w; }

  // --- les éléments d'un plan. Chacun rend une fonction (frame, painter, t)
  var FAIRE = {
    // un effet de pixelFX, par son identifiant (« impacts/heavy-landing »)
    fx: function (e) {
      var mod = X.effets[e.fx];
      if (!mod) throw new Error("effet pixelFX inconnu : " + e.fx);
      var o = Object.assign({}, e.options || {}, { x: Math.round(e.x / PX), y: Math.round(e.y / PX), flip: !!e.miroir, angle: (e.angle || 0) * Math.PI / 180 });
      if (e.palette) o.palette = rampe(e.palette);
      if (e.graine !== undefined) o.seed = e.graine;
      if (e.lumiere !== undefined) o.light = e.lumiere;
      var boucle = !!mod.meta.loop, D = boucle ? (e.duree || 2) : mod.meta.duration, vit = e.vitesse || 1, inst = null, pas = 0;
      return function (frame, p, t) {
        var u = (t - e.t) * vit;
        if (u < 0 || u >= D + (boucle ? 0.3 : 0)) return;
        var cible = Math.round(u * 120);
        if (!inst || cible < pas) { inst = K.createFx(mod, o); pas = 0; }
        while (pas < cible) { if (boucle && pas === Math.round(D * 120)) inst.stop(); inst.update(1 / 120); pas++; }
        inst.draw(frame);
      };
    },
    // une gerbe d'étincelles qui dure : une glissade sur une barre, un frottement (particules de pixelFX)
    etincelles: function (e) {
      var C = couleurs(e.couleur || "#FFB52E"), D = e.duree || 0.8, sens = e.sens || -1, x = e.x / PX, y = e.y / PX, sol = e.sol ? e.sol / PX : Infinity, ps = null, R = null, pas = 0;
      return function (frame, p, t) {
        var u = t - e.t;
        if (u < 0 || u >= D + 0.9) return;
        var cible = Math.round(u * 120);
        if (!ps || cible < pas) { R = new K.Rng(e.graine || 7); ps = new K.Particles({ rng: R, sparks: [C[7], C[6], C[5], C[3]], ground: function () { return sol; } }); pas = 0; }
        while (pas < cible) {
          if (pas < D * 120) for (var i = 0; i < 2; i++) ps.spawn(K.P.SPARK, x + R.range(-1.5, 1.5), y, sens * R.range(50, 230), -R.range(5, 125), R.range(0.18, 0.55));
          ps.update(1 / 120); pas++;
        }
        ps.draw(p);
        if (u < D) p.glow(x, y, 20, C[5], 0.4 + 0.12 * (Math.round(u * 30) % 3));
      };
    },
    // le nom d'une figure, ou n'importe quel mot : les lettres tombent l'une après l'autre et claquent
    mot: function (e, ch) {
      var C = couleurs(e.couleur || ch.accent), lignes = propre(e.texte).split("|"), large = Math.max.apply(null, lignes.map(largeur).concat([1]));
      var k = e.taille || borne(Math.floor(236 * 4 / PX / large), 2, 6), x = e.x / PX, D = e.duree || 1.6, chute = e.sortie === "chute";
      return function (frame, p, t) {
        var u = t - e.t;
        if (u < 0 || u >= D + (chute ? 0.5 : 0)) return;
        var fin = D - 0.22, s = e.secousse ? UI.shake(u, 4, 0, 0.3, 5) : [0, 0];
        var r = part(u, 0.5, 0.82), w = large * k, avant = 0;
        lignes.forEach(function (txt, n) {
        var rang = avant, base = e.y / PX + 3.5 * k + (n - (lignes.length - 1) / 2) * 9 * k; avant += txt.length;
        mot(p, txt, { cx: x + s[0], base: Math.round(base) + s[1], k: k, C: C, contour: ch.encre, ombre: ch.ombre, penche: e.penche || 0,
          reflet: r > 0 && r < 1 ? x - w / 2 - 14 + (w + 40) * r : undefined,
          geste: function (j) {
            var i = rang + j, v = u - i * 0.028;
            if (v < 0) return null;
            var m = { dy: v < 0.09 ? -20 * Math.pow(1 - v / 0.09, 2) : 0, sy: v >= 0.09 && v < 0.13 ? 0.82 : 1, sx: v >= 0.09 && v < 0.13 ? 1.1 : 1, flash: v >= 0.09 && v < 0.16 ? 1 : 0, a: 1 };
            if (chute) { var q = u - fin - i * 0.03; if (q > 0) { m.dy = 620 * q * q; m.a = 1 - part(q, 0.3, 0.45); } }
            else if (u > fin) { m.a = 1 - part(u, fin, D); m.dy = -Math.round(5 * part(u, fin, D)); }
            return m;
          } });
        });
      };
    },
    // « +100 » : jaillit à l'endroit de la figure, flotte, puis file vers le score en semant des étincelles
    points: function (e, ch) {
      var C = couleurs(e.couleur || ch.accent), txt = String(e.valeur), k = e.taille || 4, x = e.x / PX, y = e.y / PX;
      var TV = e.t_vol || 0.55, DV = 0.34, but = e.vers ? [e.vers[0] / PX, e.vers[1] / PX] : null;
      return function (frame, p, t) {
        var u = t - e.t;
        if (u < 0 || u >= (but ? TV + DV : TV + 0.3)) return;
        var monte = -24 * (1 - Math.exp(-7 * u)), cx = x, by = y + monte, kk = u < 0.05 ? k + 1 : k, a = 1;
        if (u > TV && but) {
          var v = (u - TV) / DV, q = v * v * (3 - 2 * v), arc = Math.sin(Math.PI * q) * -16;
          for (var i = 1; i <= 7; i++) {                     // la traînée : des étoiles laissées sur le chemin
            var vi = v - i * 0.055; if (vi <= 0) continue;
            var qi = vi * vi * (3 - 2 * vi), tx = x + (but[0] - x) * qi, ty = y + monte + (but[1] - y - monte) * qi + Math.sin(Math.PI * qi) * -16;
            K.sparkle(p, tx + (K.rand(i, 4) - 0.5) * 8, ty + (K.rand(i, 9) - 0.5) * 8, 3.4 - i * 0.4, C[7], C[5], 0.4);
          }
          cx = x + (but[0] - x) * q; by = y + monte + (but[1] - y - monte) * q + arc; kk = Math.max(1, Math.round(k * (1 - 0.7 * q)));
        } else if (u > TV) { a = 1 - part(u, TV, TV + 0.3); by -= 8 * part(u, TV, TV + 0.3); }
        mot(p, txt, { cx: cx, base: by + 3.5 * kk, k: kk, C: C, contour: ch.encre, ombre: ch.ombre, geste: function () { return { flash: u < 0.07 ? 1 : 0, a: a }; } });
        if (u < 0.3) p.glow(cx, by, 34, C[5], 0.5 * (1 - u / 0.3));
      };
    },
    // le compteur en haut de l'image : il monte quand des points arrivent, et ne redescend jamais
    score: function (e, ch) {
      var B = couleurs(e.couleur || ch.accent), T = couleurs(e.couleur_titre || "#FFFFFF"), N = e.chiffres || 5, k = e.taille || 3, x = e.x / PX, y = e.y / PX, D = e.duree, gains = e.gains || [];
      function valeur(t) { var v = e.depart || 0; gains.forEach(function (g) { v += Math.round(g[1] * part(t, g[0], g[0] + 0.32)); }); return v; }
      return function (frame, p, t) {
        var u = t - e.t;
        if (u < 0 || u >= D) return;
        var glisse = -40 * Math.pow(1 - part(u, 0, 0.22), 3) - 46 * Math.pow(part(u, D - 0.25, D), 2), s = e.t_perdu !== undefined ? UI.shake(t, 4, e.t_perdu, 0.35, 9) : [0, 0];
        var chaud = 0; gains.forEach(function (g) { if (t >= g[0] && t < g[0] + 0.42) chaud = Math.max(chaud, 1 - (t - g[0]) / 0.42); });
        var h = y + Math.round(glisse) + s[1], txt = String(valeur(t)); while (txt.length < N) txt = "0" + txt;
        p.text(propre(e.titre || "SCORE", true), x + s[0], h, T[5], { font: "mini", scale: 2, outline: ch.encre });
        var nuls = txt.length - String(valeur(t)).length;     // les zéros de tête restent éteints
        mot(p, txt, { x0: x + s[0], base: h + 14 + 7 * k, k: k, C: chaud > 0 ? B : T, contour: ch.encre, ombre: ch.ombre,
          geste: function (i) { return { a: i < nuls ? 0.5 : 1, dy: i >= nuls && chaud > 0.72 ? -2 : 0, flash: i >= nuls && chaud > 0.85 ? 1 : 0 }; } });
        if (chaud > 0) p.glow(x + 9 * k, h + 14 + 3.5 * k, 46, B[4], 0.4 * chaud);
      };
    }
  };

  // --- le calque : un petit tableau de gros pixels, agrandi sans lissage
  function creer(canvas, elements, charte, px) {
    PX = px;
    var w = canvas.width / PX, h = canvas.height / PX, g = canvas.getContext("2d"), petit = document.createElement("canvas");
    petit.width = w; petit.height = h;
    var pg = petit.getContext("2d"), frame = K.createFrame(w, h), im = pg.createImageData(w, h);
    var ch = { accent: charte.accent, encre: K.hex(charte.encre), ombre: K.scale(K.hex(charte.encre), 0.45) };
    var faits = elements.map(function (e) { var f = FAIRE[e.type || "fx"]; if (!f) throw new Error("élément inconnu : " + e.type); return f(e, ch); });
    return function (t) {
      K.clearFrame(frame);
      faits.forEach(function (f) { f(frame, K.painterFor(frame), t); });
      K.composite(frame, im.data, null);
      pg.putImageData(im, 0, 0);
      g.clearRect(0, 0, canvas.width, canvas.height); g.imageSmoothingEnabled = false;
      g.drawImage(petit, 0, 0, canvas.width, canvas.height);
    };
  }
  window.Pixels = { creer: creer, rampe: rampe, largeur: largeur };
})();
