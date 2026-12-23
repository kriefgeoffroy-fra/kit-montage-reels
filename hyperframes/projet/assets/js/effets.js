/* Outils communs des sept effets (navigateur, téléphone, éclat, orbite, annotation, conversation ; le snap zoom se fait
   en Python) et des animations (texte, graphique, particules, loupe, transition, compare). Tout ce qui bouge est
   fonction du temps : pas de hasard non fixé, pas de minuterie (contrat de HyperFrames).
   Couleurs et polices viennent des variables de la page (charte), avec les valeurs par défaut de CHARTE. */
(function () {
  "use strict";
  var CHARTE = {
    fond: "#15171C",      // fonds des pastilles, des fenêtres sombres (kit/charte.json)
    accent: "#3EC6FF",    // ce qui doit claquer : anneau, feutre, bulles envoyées
    texte: "#FFFFFF",
    encre: "#15171C",     // texte sur fond clair
    alerte: "#E63946",
    papier: "#FAF7F0"
  };

  function graine(n) {                      // générateur pseudo-aléatoire fixé (mulberry32)
    var a = (n >>> 0) || 1;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function borne(x, a, b) { return Math.max(a, Math.min(b, x)); }
  function mix(a, b, p) { return a + (b - a) * p; }
  function part(t, t0, t1) { return borne((t - t0) / Math.max(1e-6, t1 - t0), 0, 1); }   // 0..1 entre t0 et t1
  var E = {
    lisse: function (p) { p = borne(p, 0, 1); return p * p * (3 - 2 * p); },
    sortie3: function (p) { p = borne(p, 0, 1); return 1 - Math.pow(1 - p, 3); },
    sortie5: function (p) { p = borne(p, 0, 1); return 1 - Math.pow(1 - p, 5); },
    entree3: function (p) { p = borne(p, 0, 1); return p * p * p; },
    expo: function (p) { p = borne(p, 0, 1); return p >= 1 ? 1 : 1 - Math.pow(2, -10 * p); },
    entreeSortie: function (p) { p = borne(p, 0, 1); return p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2; },
    recul: function (p, k) { k = k === undefined ? 1.7 : k; p = borne(p, 0, 1); var c = k + 1; return 1 + c * Math.pow(p - 1, 3) + k * Math.pow(p - 1, 2); },
    // ressort amorti : 0 à t=0, oscille autour de 1 et s'y pose
    ressort: function (t, raideur, amorti) {
      if (t <= 0) return 0;
      raideur = raideur || 9; amorti = amorti || 7;
      return 1 - Math.exp(-amorti * t) * Math.cos(raideur * t);
    }
  };

  // Courbes de GSAP, par leur nom (« power2.out », « back.out(1.7) », « elastic.out(1,0.35) ») : la bibliothèque est déjà
  // chargée par chaque page. Renvoie une fonction de 0..1, bornée ; sans GSAP, une sortie cubique.
  var COURBES = {};
  function courbe(nom) {
    if (!COURBES[nom]) {
      var f = (window.gsap && window.gsap.parseEase) ? window.gsap.parseEase(nom) : null;
      COURBES[nom] = f ? function (p) { return f(borne(p, 0, 1)); } : E.sortie3;
    }
    return COURBES[nom];
  }

  function variables() {
    return (window.__hyperframes && window.__hyperframes.getVariables) ? window.__hyperframes.getVariables() : {};
  }
  // charte : couleurs de la page (variables c_fond, c_accent, c_texte, c_encre ; la variable « fond » reste celle du kit,
  // transparent ou apercu) par-dessus CHARTE
  function charte(V) {
    var c = {};
    for (var k in CHARTE) c[k] = (V && V["c_" + k]) ? String(V["c_" + k]) : CHARTE[k];
    c.police = (V && V.police === "poppins") ? "poppins" : "inter";
    c.titre = c.police === "poppins" ? '"Anton", "Poppins", sans-serif' : '"Inter Display", "Inter", sans-serif';
    c.corps = c.police === "poppins" ? '"Poppins", sans-serif' : '"Inter", "Inter Display", sans-serif';
    c.graisseTitre = c.police === "poppins" ? 400 : 900;
    return c;
  }
  function rgba(hex, a) {
    var h = String(hex).replace("#", "");
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var n = parseInt(h, 16);
    return "rgba(" + ((n >> 16) & 255) + "," + ((n >> 8) & 255) + "," + (n & 255) + "," + a + ")";
  }
  // fond d'aperçu : une pièce floutée qui bouge un peu, pour juger un calque sans rushs
  function apercu(g, t, w, h) {
    var gr = g.createLinearGradient(0, 0, 0, h);
    gr.addColorStop(0, "#1d2733"); gr.addColorStop(0.5, "#39475a"); gr.addColorStop(1, "#6b5a48");
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    [[200, 260, 220, "255,236,200"], [760, 420, 260, "220,235,255"], [520, 1500, 300, "255,220,180"]].forEach(function (l, k) {
      var x = l[0] + 40 * Math.sin(t * 0.5 + k), y = l[1] + 20 * Math.cos(t * 0.4 + k * 2), r = l[2];
      var rg = g.createRadialGradient(x, y, 0, x, y, r);
      rg.addColorStop(0, "rgba(" + l[3] + ",.45)"); rg.addColorStop(1, "rgba(" + l[3] + ",0)");
      g.fillStyle = rg; g.fillRect(x - r, y - r, 2 * r, 2 * r);
    });
    // une silhouette pour juger ce qui passe derrière la tête
    g.fillStyle = "rgba(20,24,30,.85)";
    g.beginPath(); g.ellipse(540, 700, 150, 190, 0, 0, Math.PI * 2); g.fill();
    g.beginPath(); g.moveTo(250, 1920); g.bezierCurveTo(260, 1150, 360, 980, 540, 960); g.bezierCurveTo(720, 980, 820, 1150, 830, 1920); g.fill();
  }
  window.Effets = { CHARTE: CHARTE, graine: graine, borne: borne, mix: mix, part: part, E: E, courbe: courbe,
                    variables: variables, charte: charte, rgba: rgba, apercu: apercu };
})();
