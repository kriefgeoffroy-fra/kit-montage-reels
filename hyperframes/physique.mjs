// La chute des ballons, calculée une fois pour toutes avant le rendu (moteur Rapier, @dimforge/rapier3d-compat, Apache-2.0).
// Lancé par physique.py : node physique.mjs scenario.json sortie.js impacts.json
//
// Entrée (pixels de l'image, secondes) : nombre, rayon, forme (balle ou ovale), profondeur, largeur, hauteur, fps, duree,
// t_pluie, d_pluie, t_sortie (-1 : rien ne sort), gravite (px/s²), rebond, frottement, graine, sol (y du sol),
// obstacles [[x0, y0, x1, y1], ...] et leur epaisseur : ils tiennent le devant du tas, un rang de ballons passe toujours derrière.
// Sortie : un script que la page charge (positions et rotations de chaque ballon à chaque image, en entiers sur 16 bits) et
// les impacts (instant, abscisse, force), dont physique.py tire le son. Même scénario, même graine : même chute, au bit près.
import { readFileSync, writeFileSync } from "node:fs";
import RAPIER from "@dimforge/rapier3d-compat";

const [, , entree, sortie, fichierImpacts] = process.argv;
const S = JSON.parse(readFileSync(entree, "utf8"));
const alerte = console.warn; console.warn = () => {};      // un avertissement sans objet du chargeur du moteur
await RAPIER.init();
console.warn = alerte;

const U = 100;                                             // une unité vaut 100 pixels, comme dans balles.js
const W = S.largeur, H = S.hauteur, N = S.nombre, R = S.rayon / U, PROF = S.profondeur / U;
const PAS = 1 / 240, IMAGES = Math.round(S.duree * S.fps);
const X = (px) => (px - W / 2) / U, Y = (px) => (H / 2 - px) / U;

let etat = S.graine >>> 0 || 1;
function hasard() {                                        // mulberry32, le même générateur que effets.js
  etat = (etat + 0x6d2b79f5) >>> 0;
  let t = etat;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
const entre = (a, b) => a + (b - a) * hasard();

const PENTE = 0.22;                                        // la scène penche un peu vers le fond : le dessus du chiffre se vide
const monde = new RAPIER.World({ x: 0, y: -S.gravite / U, z: (-S.gravite / U) * PENTE });
monde.timestep = PAS;
const fixe = (hx, hy, hz, x, y, z, rebond, frottement = S.frottement) =>
  monde.createCollider(RAPIER.ColliderDesc.cuboid(hx, hy, hz).setTranslation(x, y, z).setRestitution(rebond).setFriction(frottement));
const HAUT = 60;
fixe(3, HAUT, PROF, X(0) - 3, 0, 0, 0.3, 0);               // les bords de l'image, la vitre de devant et celle du fond : lisses,
fixe(3, HAUT, PROF, X(W) + 3, 0, 0, 0.3, 0);               // pour que rien ne s'arc-boute
fixe(W / U, HAUT, 3, 0, 0, PROF / 2 + 3, 0.1, 0);
fixe(W / U, HAUT, 3, 0, 0, -PROF / 2 - 3, 0.1, 0);
const amovibles = [fixe(W / U, 3, PROF, 0, Y(S.sol) - 3, 0, S.rebond)];
const EP = S.epaisseur / U;                                // le chiffre glisse : rien n'y reste collé
for (const [x0, y0, x1, y1] of S.obstacles || [])
  amovibles.push(fixe((x1 - x0) / 2 / U, (y1 - y0) / 2 / U, EP / 2 + 0.5, X((x0 + x1) / 2), Y((y0 + y1) / 2), PROF / 2 - EP / 2 + 0.5, S.rebond * 0.75, 0.02));

function forme() {
  if (S.forme !== "ovale") return [RAPIER.ColliderDesc.ball(R)];
  // ballon ovale : l'enveloppe d'un ellipsoïde aux proportions de celui de balles.js (0,64 ; 1,08 ; 0,64)
  const pts = [];
  for (let i = 0; i <= 8; i++) for (let j = 0; j < 12; j++) {
    const a = (i / 8) * Math.PI, b = (j / 12) * 2 * Math.PI;
    pts.push(0.64 * R * Math.sin(a) * Math.cos(b), 1.08 * R * Math.cos(a), 0.64 * R * Math.sin(a) * Math.sin(b));
  }
  return [RAPIER.ColliderDesc.convexHull(new Float32Array(pts))];
}

const ballons = [], pos = new Int16Array(N * IMAGES * 3), rot = new Int16Array(N * IMAGES * 4), impacts = [];
const HORS = -32768;                                       // un ballon pas encore lâché
pos.fill(HORS);
const depart = (i) => S.t_pluie + S.d_pluie * (i / Math.max(1, N - 1));
const y0 = H / 2 / U + R * 1.2, zMax = Math.max(0, PROF / 2 - R);

function lacher(t) {
  // une place libre au-dessus de l'image ; s'il n'y en a pas, le ballon attend le pas suivant
  for (let essai = 0; essai < 24; essai++) {
    const x = entre(X(0) + R, X(W) - R), z = entre(-zMax, zMax), y = y0 + entre(0, 3 * R);
    let libre = true;
    for (let k = ballons.length - 1; k >= 0 && libre; k--) {
      const q = ballons[k].corps.translation();
      if (q.y > y0 - 3 * R && Math.hypot(q.x - x, q.y - y, q.z - z) < 2.04 * R) libre = false;
    }
    if (!libre) continue;
    const corps = monde.createRigidBody(RAPIER.RigidBodyDesc.dynamic().setTranslation(x, y, z)
      .setLinvel(entre(-1.4, 1.4), -entre(7, 10), 0).setAngvel({ x: entre(-5, 5), y: entre(-5, 5), z: entre(-7, 7) })
      .setLinearDamping(0.04).setAngularDamping(0.5).setCcdEnabled(true));
    for (const f of forme()) monde.createCollider(f.setRestitution(S.rebond).setFriction(S.frottement).setDensity(1), corps);
    const v = corps.linvel();
    ballons.push({ corps, v: [v.x, v.y, v.z], dernier: -1 });
    return true;
  }
  return false;
}

const total = Math.round((IMAGES / S.fps) / PAS), parImage = Math.round(1 / S.fps / PAS);
let ouvert = false, retard = 0;
const G = S.gravite / U;
for (let k = 0; k < total; k++) {
  const t = k * PAS;
  if (k % parImage === 0) {
    const im = k / parImage;
    ballons.forEach((b, i) => {
      const p = b.corps.translation(), q = b.corps.rotation(), a = (im * N + i) * 3, c = (im * N + i) * 4;
      const borne = (v) => Math.max(-32767, Math.min(32767, Math.round(v * 800)));   // au 800e d'unité : 0,125 px
      pos[a] = borne(p.x); pos[a + 1] = borne(p.y); pos[a + 2] = borne(p.z);
      rot[c] = Math.round(q.x * 32767); rot[c + 1] = Math.round(q.y * 32767); rot[c + 2] = Math.round(q.z * 32767); rot[c + 3] = Math.round(q.w * 32767);
    });
  }
  while (ballons.length < N && depart(ballons.length) <= t) if (!lacher(t)) { retard = t - depart(ballons.length); break; }
  if (S.t_sortie >= 0 && !ouvert && t >= S.t_sortie) {     // le sol et le chiffre se dérobent : tout tombe hors de l'image
    ouvert = true;
    amovibles.forEach((c) => monde.removeCollider(c, true));
    monde.gravity = { x: 0, y: -G * 1.7, z: 0 };
    ballons.forEach((b) => b.corps.wakeUp());
  }
  monde.step();
  for (const b of ballons) {
    const v = b.corps.linvel(), g = ouvert ? G * 1.7 : G;
    const choc = Math.hypot(v.x - b.v[0], v.y - b.v[1] + g * PAS, v.z - b.v[2] + (ouvert ? 0 : g * PENTE * PAS));
    if (choc > 1.6 && t - b.dernier > 0.05 && !ouvert) {
      impacts.push([+(t + PAS).toFixed(4), Math.round(b.corps.translation().x * U + W / 2), +choc.toFixed(2)]);
      b.dernier = t;
    }
    b.v = [v.x, v.y, v.z];
  }
}

// contrôle : tous les ballons sont lâchés, tous sont dans l'image quand le calme revient, et (presque) aucun n'est resté
// coincé au-dessus du chiffre
const imCalme = Math.min(IMAGES - 1, Math.max(0, Math.floor((S.t_sortie >= 0 ? S.t_sortie : S.duree) * S.fps) - 1));
const bas = Math.max(0, ...(S.obstacles || []).map((o) => o[3]));
let dedans = 0, haut = H, vite = 0, perches = 0;
for (let i = 0; i < N; i++) {
  const a = (imCalme * N + i) * 3;
  if (pos[a] === HORS) continue;
  const x = (pos[a] / 800) * U + W / 2, y = H / 2 - (pos[a + 1] / 800) * U;
  if (x > 0 && x < W && y > 0 && y < H) { dedans++; haut = Math.min(haut, y); if (y < bas) perches++; }
  if (imCalme > 0) vite = Math.max(vite, Math.hypot(pos[a] - pos[a - N * 3], pos[a + 1] - pos[a - N * 3 + 1]) / 800 * U * S.fps);
}
const b64 = (t) => Buffer.from(t.buffer, t.byteOffset, t.byteLength).toString("base64");
writeFileSync(sortie, "window.CHUTE=" + JSON.stringify({ n: N, images: IMAGES, fps: S.fps, rayon: S.rayon, unite: 800, pos: b64(pos), rot: b64(rot) }) + ";\n");
writeFileSync(fichierImpacts, JSON.stringify(impacts));
console.log(JSON.stringify({ laches: ballons.length, dedans, perches, haut: Math.round(haut), vite: Math.round(vite), impacts: impacts.length, retard: +retard.toFixed(2) }));
