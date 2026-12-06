import React from 'react';
import {AbsoluteFill, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {couleur, POPPINS, rotCss, SERIE} from '../charte';
import {chargerPolices} from '../polices';
import {clamp01, popCharte, sortieCubique} from '../composants/anim';
import {Eclat} from '../composants/Eclat';
import {Odometre} from '../composants/Odometre';
import {Pilule} from '../composants/Pilule';

chargerPolices();

// Compteur de la série : un nombre qui grimpe dans une pastille, un libellé dessous.
// Même géométrie et même pop que les pastilles de la série (serie/charte.py), avec en plus
// des roues qui tournent, la valeur finale qui claque, un éclat et un reflet à l'arrivée.
// Le calque est transparent : outils/rendre.py le sort en images PNG, outils/poser.py le pose sur la vidéo.
// Tous les temps sont en secondes depuis la première image du calque.

export type Etape = {t: number; de: number; a: number; duree: number};

export type CompteurSerieProps = {
  etapes: Etape[]; // comme dans plan.py ; une étape de durée 0 roule en 0,2 s et arrive à son instant
  libelle: string;
  couleurNombre: string;
  couleurLibelle: string;
  cx: number;
  cy: number;
  cyLibelle: number;
  size: number;
  sizeLibelle: number;
  largeur: number; // pastille du nombre, calculée comme charte.py (outils/compteur.py le fait)
  hauteur: number;
  largeurLibelle: number;
  hauteurLibelle: number;
  rot: number; // angles ASS, comme charte.py
  rotLibelle: number;
  marge: number; // pixels ajoutés de chaque côté : pour recouvrir une ancienne pastille gravée dans la vidéo
  departLibelle: number;
  enveloppe: number; // secondes d'incertitude sur le départ d'une ancienne pastille (une image) ; 0 pour un compteur neuf
  fin: number; // début de la sortie
  sortie: number; // durée de la sortie
  eclat: boolean;
  duree: number; // durée du calque
};

const ROULE = 0.2;

// Plus grande échelle du pop de la charte sur une fenêtre : ce qui couvre l'ancienne pastille quel que soit
// l'instant exact de son départ dans l'image (le pop monte jusqu'à 110 ms, redescend jusqu'à 200 ms).
const popEnveloppe = (ms: number, fenetre: number) => {
  const a = ms;
  const b = ms + fenetre;
  if (b <= 110) return popCharte(b);
  if (a >= 110) return popCharte(a);
  return 1.1;
};

export const CompteurSerie: React.FC<CompteurSerieProps> = (p) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tau = frame / fps;

  const valeurA = (t: number) => {
    let v = p.etapes[0]?.de ?? 0;
    for (const e of p.etapes) {
      const d = e.duree > 0 ? e.duree : ROULE;
      const t0 = e.duree > 0 ? e.t : e.t - ROULE;
      if (t >= t0) v = e.de + (e.a - e.de) * sortieCubique((t - t0) / d);
    }
    return v;
  };
  const valeur = valeurA(tau);
  const final = p.etapes[p.etapes.length - 1]?.a ?? 0;

  const arrivees = p.etapes.filter((e) => e.a !== e.de).map((e) => (e.duree > 0 ? e.t + e.duree : e.t));
  const arrivee = arrivees.filter((t) => t <= tau + 1e-6).pop();
  const claque =
    arrivee === undefined
      ? 1
      : 1.18 - 0.18 * spring({frame: frame - Math.round(arrivee * fps), fps, config: {damping: 10, stiffness: 240, mass: 0.6}});
  const reflet = arrivee === undefined ? -1 : (tau - arrivee - 0.1) / 0.45;

  const k = clamp01((tau - p.fin) / Math.max(0.01, p.sortie));
  const echelleSortie = 1 - 0.45 * k * k;
  const opacite = 1 - k * k;

  const ms = tau * 1000;
  const fenetre = p.enveloppe * 1000;
  const sNombre = tau < 0 ? 0 : popEnveloppe(ms, fenetre) * echelleSortie;
  const msL = (tau - p.departLibelle) * 1000;
  const sLibelle = msL < 0 ? 0 : popEnveloppe(msL, fenetre) * echelleSortie;

  const L = p.largeur + 2 * p.marge;
  const H = p.hauteur + 2 * p.marge;
  const Ll = p.largeurLibelle + 2 * p.marge;
  const Hl = p.hauteurLibelle + 2 * p.marge;
  const lettres = p.libelle.split('');

  return (
    <AbsoluteFill style={{opacity: opacite}}>
      {arrivee !== undefined && p.eclat ? (
        <div style={{position: 'absolute', left: p.cx, top: p.cy, transform: `rotate(${rotCss(p.rot)}deg)`}}>
          <Eclat
            t={tau - arrivee}
            largeur={L}
            hauteur={H}
            couleurs={[SERIE.etiquette, SERIE.blanc, couleur(p.couleurLibelle), couleur(p.couleurNombre)]}
            graine={Math.round(final) + 11}
          />
        </div>
      ) : null}

      {sLibelle > 0 ? (
        <div
          style={{
            position: 'absolute',
            left: p.cx,
            top: p.cyLibelle,
            transform: `translate(-50%, -50%) rotate(${rotCss(p.rotLibelle)}deg) scale(${sLibelle})`,
          }}
        >
          <Pilule largeur={Ll} hauteur={Hl} fond={couleur(p.couleurLibelle)}>
            <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: p.sizeLibelle, lineHeight: 1, color: SERIE.encre, whiteSpace: 'pre', display: 'flex'}}>
              {lettres.map((c, i) => {
                const q = clamp01((tau - p.departLibelle - 0.05 - 0.014 * i) / 0.16);
                return (
                  <span key={i} style={{display: 'inline-block', opacity: q, transform: `translateY(${(1 - sortieCubique(q)) * 0.3}em)`}}>
                    {c}
                  </span>
                );
              })}
            </div>
          </Pilule>
        </div>
      ) : null}

      {sNombre > 0 ? (
        <div
          style={{
            position: 'absolute',
            left: p.cx,
            top: p.cy,
            transform: `translate(-50%, -50%) rotate(${rotCss(p.rot)}deg) scale(${sNombre})`,
          }}
        >
          <Pilule largeur={L} hauteur={H} fond={couleur(p.couleurNombre)} reflet={reflet}>
            <div style={{transform: `scale(${claque})`}}>
              <Odometre valeur={valeur} precedente={valeurA(tau - 1 / fps)} final={final} size={p.size} couleur={SERIE.encre} police={POPPINS} poids={800} />
            </div>
          </Pilule>
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
