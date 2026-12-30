/* Balles 3D de l'ouverture et de la signature en vagues (HyperFrames) : foot, tennis et tennis de table. Un autre s'ajoute
   dans PEINTRES (sa texture) et MATIERE (son rendu).
   Textures peintes au chargement (projection équirectangulaire), rendu Three.js transparent, 1 unité = 100 px.
   Rien d'aléatoire : un générateur à graine fixe, pour que chaque rendu donne la même image.
   Usage : var b = Balles.creer(canvas, 1080, 1920); b.poser({ x, y, r, sport, angle, ecrase, opacite }); b.rendre(); */
(function () {
  "use strict";
  var T = THREE;
  var COUL = { couleur_1: "#4ECDC4", couleur_2: "#FF6B6B", encre: "#1A1A2E", blanc: "#F4F6F8" };   // serie/serie.json

  function toile(w, h) { var c = document.createElement("canvas"); c.width = w; c.height = h; return c; }
  var graine = 1234567;
  function hasard() { graine = graine + 0x6D2B79F5 | 0; var t = Math.imul(graine ^ graine >>> 15, 1 | graine); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }
  function tampon(g, w, h, x, y, z, r, col) {
    var th = Math.acos(Math.max(-1, Math.min(1, y))), ph = Math.atan2(z, -x); if (ph < 0) ph += Math.PI * 2;
    var cx = ph / (Math.PI * 2) * w, cy = th / Math.PI * h, ry = r / Math.PI * h, rx = Math.min(w / 2, ry / Math.max(Math.sin(th), 0.05));
    g.fillStyle = col;
    for (var d = -w; d <= w; d += w) { var X = cx + d; if (X + rx < 0 || X - rx > w) continue; g.beginPath(); g.ellipse(X, cy, rx, ry, 0, 0, Math.PI * 2); g.fill(); }
  }
  function cercle(nx, ny, nz, n, f) {
    var L = Math.hypot(nx, ny, nz); nx /= L; ny /= L; nz /= L;
    var ax = Math.abs(nx) < 0.9 ? 1 : 0, ay = ax ? 0 : 1;
    var ux = -nz * ay, uy = nz * ax, uz = nx * ay - ny * ax, lu = Math.hypot(ux, uy, uz); ux /= lu; uy /= lu; uz /= lu;
    var vx = ny * uz - nz * uy, vy = nz * ux - nx * uz, vz = nx * uy - ny * ux;
    for (var i = 0; i < n; i++) { var t = i / n * Math.PI * 2, c = Math.cos(t), s = Math.sin(t); f(ux * c + vx * s, uy * c + vy * s, uz * c + vz * s, t); }
  }
  function surSphere(th, ph) { return [-Math.cos(ph) * Math.sin(th), Math.cos(th), Math.sin(ph) * Math.sin(th)]; }
  // peinture texel par texel : f(x, y, z) rend [r, g, b] de 0 à 255
  function parTexel(w, h, f) {
    var c = toile(w, h), g = c.getContext("2d"), im = g.createImageData(w, h), d = im.data;
    for (var j = 0; j < h; j++) {
      var th = (j + 0.5) / h * Math.PI, st = Math.sin(th), y = Math.cos(th);
      for (var i = 0; i < w; i++) {
        var ph = (i + 0.5) / w * Math.PI * 2, x = -Math.cos(ph) * st, z = Math.sin(ph) * st, k = (j * w + i) * 4, c3 = f(x, y, z);
        d[k] = c3[0]; d[k + 1] = c3[1]; d[k + 2] = c3[2]; d[k + 3] = 255;
      }
    }
    g.putImageData(im, 0, 0);
    return c;
  }
  function rgb(h) { return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]; }
  function melange(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; }
  function bruit(x, y, z) { var s = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453; return s - Math.floor(s); }

  var W = 2048, H = 1024;
  var PEINTRES = {
    tennis: function () {
      var c = toile(W, H), g = c.getContext("2d"); g.fillStyle = "#cfe23e"; g.fillRect(0, 0, W, H);
      var a = 0.7, b = 0.3, k = 2 * Math.sqrt(a * b), n = 1800;
      [[0.05, "#a3b42a"], [0.034, "#f3f5e8"]].forEach(function (rc) { for (var i = 0; i < n; i++) { var t = i / n * Math.PI * 2; tampon(g, W, H, a * Math.cos(t) + b * Math.cos(3 * t), k * Math.sin(2 * t), a * Math.sin(t) - b * Math.sin(3 * t), rc[0], rc[1]); } });
      return c;
    },
    // foot : 12 pentagones noirs (sommets de l'icosaèdre) et 20 hexagones blancs (centres de ses faces)
    foot: function () {
      var f = (1 + Math.sqrt(5)) / 2, ico = [], cent = [];
      [[-1, f, 0], [1, f, 0], [-1, -f, 0], [1, -f, 0], [0, -1, f], [0, 1, f], [0, -1, -f], [0, 1, -f], [f, 0, -1], [f, 0, 1], [-f, 0, -1], [-f, 0, 1]].forEach(function (v) { var l = Math.hypot(v[0], v[1], v[2]); ico.push([v[0] / l, v[1] / l, v[2] / l, 1]); });
      for (var a = 0; a < 12; a++) for (var b = a + 1; b < 12; b++) for (var c = b + 1; c < 12; c++) {
        var A = ico[a], Bv = ico[b], Cv = ico[c];
        var dab = A[0] * Bv[0] + A[1] * Bv[1] + A[2] * Bv[2], dbc = Bv[0] * Cv[0] + Bv[1] * Cv[1] + Bv[2] * Cv[2], dca = Cv[0] * A[0] + Cv[1] * A[1] + Cv[2] * A[2];
        if (dab > 0.4 && dbc > 0.4 && dca > 0.4) { var m = [A[0] + Bv[0] + Cv[0], A[1] + Bv[1] + Cv[1], A[2] + Bv[2] + Cv[2]], lm = Math.hypot(m[0], m[1], m[2]); cent.push([m[0] / lm, m[1] / lm, m[2] / lm, 0]); }
      }
      var tous = ico.concat(cent), NOIR = [24, 24, 28], BLANC = [242, 243, 245], COUTURE = [120, 124, 132];
      return parTexel(1536, 768, function (x, y, z) {
        var b1 = -2, b2 = -2, k1 = 0;
        for (var i = 0; i < tous.length; i++) { var d = x * tous[i][0] + y * tous[i][1] + z * tous[i][2]; if (d > b1) { b2 = b1; b1 = d; k1 = i; } else if (d > b2) b2 = d; }
        var col = tous[k1][3] ? NOIR : BLANC;
        return melange(COUTURE, col, Math.min(1, Math.max(0, ((b1 - b2) - 0.003) / 0.006)));
      });
    },
    // tennis de table : balle orange mate, trois étoiles et « 40+ » (le format officiel) dessinés au trait, sans marque
    ping: function () {
      var c = toile(W, H), g = c.getContext("2d"), ENCRE = "#14233a"; g.fillStyle = "#ffa136"; g.fillRect(0, 0, W, H);
      g.fillStyle = "rgba(150,62,0,.16)"; g.fillRect(0, H / 2 - 2, W, 4);                       // la ligne de collage, à peine visible
      function etoile(x, y, r) { g.beginPath(); for (var i = 0; i < 10; i++) { var a = -Math.PI / 2 + i * Math.PI / 5, q = i % 2 ? r * 0.42 : r; g[i ? "lineTo" : "moveTo"](x + q * Math.cos(a), y + q * Math.sin(a)); } g.closePath(); g.fill(); }
      function marque(cx, cy, k) {
        g.save(); g.translate(cx, cy); g.scale(k, k); g.fillStyle = ENCRE; g.strokeStyle = ENCRE; g.lineWidth = 27; g.lineCap = "round"; g.lineJoin = "round";
        etoile(-104, -86, 50); etoile(0, -98, 50); etoile(104, -86, 50);
        g.beginPath(); g.moveTo(-64, 116); g.lineTo(-64, -8); g.lineTo(-138, 74); g.lineTo(-36, 74); g.stroke();   // 4
        g.beginPath(); g.ellipse(34, 54, 40, 62, 0, 0, Math.PI * 2); g.stroke();                                  // 0
        g.beginPath(); g.moveTo(104, 54); g.lineTo(160, 54); g.moveTo(132, 26); g.lineTo(132, 82); g.stroke();     // +
        g.restore();
      }
      for (var q = 0; q < 4; q++) marque(W * (q + 0.5) / 4, H * (q % 2 ? 0.42 : 0.58), 0.92);
      return c;
    }
  };
  var MATIERE = {
    tennis: { roughness: 0.95, sheen: 1, sheenRoughness: 0.5, sheenColor: "#f4ffa8", envMapIntensity: 0.6 },
    foot: { roughness: 0.4, clearcoat: 0.5, clearcoatRoughness: 0.25, envMapIntensity: 1 },
    ping: { roughness: 0.55, sheen: 0.8, sheenRoughness: 0.5, sheenColor: "#ffe0b8", envMapIntensity: 1.15, emissive: "#ff7a12", emissiveIntensity: 0.34 }   // le celluloïd laisse passer un peu de lumière
  };

  function creer(canvas, largeur, hauteur) {
    var renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(1); renderer.setSize(largeur, hauteur, false);
    renderer.outputColorSpace = T.SRGBColorSpace; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
    renderer.setClearColor(0x000000, 0);
    var scene = new T.Scene();
    var camera = new T.PerspectiveCamera(30, largeur / hauteur, 1, 200);
    camera.position.set(0, 0, (hauteur / 200) / Math.tan(T.MathUtils.degToRad(15)));
    (function () {
      var salle = new T.Scene();
      salle.add(new T.Mesh(new T.SphereGeometry(20, 32, 16), new T.MeshBasicMaterial({ color: 0x07111d, side: T.BackSide })));
      function panneau(w, h, hex, k, x, y, z) { var m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(hex).multiplyScalar(k), side: T.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); salle.add(m); }
      panneau(7, 4, "#fff1d6", 4.2, -6, 7, 5); panneau(1.4, 9, "#9cc8ee", 2.8, 8, 0.5, -3); panneau(6, 1, "#ffffff", 1.2, 1, -7, 4); panneau(4, 4, "#dfe8ff", 0.8, 3, 2, 9);
      var pm = new T.PMREMGenerator(renderer); scene.environment = pm.fromScene(salle, 0.035).texture; pm.dispose();
    })();
    var cle = new T.DirectionalLight(0xfff0d8, 1.5); cle.position.set(-4, 5, 6); scene.add(cle);
    var contre = new T.DirectionalLight(0x9cc8ee, 2.0); contre.position.set(5, 1.5, -4); scene.add(contre);
    var geo = new T.SphereGeometry(1, 128, 96), peaux = {}, balles = [];
    function peau(sport) {
      if (!peaux[sport]) {
        var t = new T.CanvasTexture((PEINTRES[sport] || PEINTRES.foot)()); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; t.wrapS = T.RepeatWrapping;
        var o = Object.assign({ map: t }, MATIERE[sport] || MATIERE.foot);
        if (o.sheenColor) o.sheenColor = new T.Color(o.sheenColor);
        peaux[sport] = new T.MeshPhysicalMaterial(o);
      }
      return peaux[sport];
    }
    var AXE = new T.Vector3(0.35, 1, 0.2).normalize(), Z = new T.Vector3(0, 0, 1), qa = new T.Quaternion(), qb = new T.Quaternion();
    var m1 = new T.Matrix4(), m2 = new T.Matrix4(), m3 = new T.Matrix4();
    // poser(liste) : chaque entrée { x, y, r, sport, angle, ecrase (1 = rond), opacite } en pixels de l'image
    // axe (facultatif) : direction de l'écrasement dans l'image, en radians depuis la verticale, vers la droite ;
    // sans lui, l'écrasement suit l'axe de la balle, qui tourne avec elle
    function poser(liste) {
      while (balles.length < liste.length) { var m = new T.Mesh(geo, peau("foot")); scene.add(m); balles.push(m); }
      balles.forEach(function (m, i) {
        var e = liste[i]; m.visible = !!e;
        if (!e) return;
        var mat = peau(e.sport || "foot");
        if (e.opacite != null && e.opacite < 1) {
          if (!mat.userData.fantome) { mat.userData.fantome = mat.clone(); mat.userData.fantome.transparent = true; mat.userData.fantome.depthWrite = false; }
          m.material = mat.userData.fantome; m.material.opacity = e.opacite;
        } else m.material = mat;
        var s = e.r / 100, ec = e.ecrase == null ? 1 : e.ecrase;
        m.position.set((e.x - largeur / 2) / 100, (hauteur / 2 - e.y) / 100, e.z || 0);
        m.scale.set(s / Math.sqrt(ec), s * ec, s / Math.sqrt(ec));
        qa.setFromAxisAngle(Z, e.penche || 0); qb.setFromAxisAngle(AXE, e.angle || 0);
        m.quaternion.copy(qa).multiply(qb);
        m.matrixAutoUpdate = e.axe == null;
        if (e.axe != null) {
          m.matrix.makeTranslation(m.position.x, m.position.y, m.position.z).multiply(m1.makeRotationZ(-e.axe))
            .multiply(m2.makeScale(m.scale.x, m.scale.y, m.scale.z)).multiply(m3.makeRotationZ(e.axe)).multiply(m1.makeRotationFromQuaternion(m.quaternion));
          m.matrixWorldNeedsUpdate = true;
        }
        m.renderOrder = e.opacite != null && e.opacite < 1 ? -1 : 0;
      });
    }
    function rendre() { renderer.clear(); renderer.render(scene, camera); }
    // scene, camera et cle (la lumière principale) : pour une page qui pose elle-même des ballons par centaines (ballons.html)
    return { poser: poser, rendre: rendre, peau: peau, renderer: renderer, scene: scene, camera: camera, cle: cle };
  }
  window.Balles = { creer: creer, sports: Object.keys(PEINTRES), couleurs: COUL };
})();
