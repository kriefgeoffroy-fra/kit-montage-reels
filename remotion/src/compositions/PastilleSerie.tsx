import React from 'react';
import {AbsoluteFill, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {couleur, POPPINS, rotCss, SERIE} from '../charte';
import {chargerPolices} from '../polices';
import {clamp01, popCharte, sortieCubique} from '../composants/anim';
import {Eclat} from '../composants/Eclat';
import {Odometre} from '../composants/Odometre';
import {Pilule} from '../composants/Pilule';

chargerPolices();

// Mot qui pope de la série (pastille() de charte.py) : une ou plusieurs lignes, pastilles empilées et désaxées.
// Si une ligne contient un nombre (« 12 PAR GROUPE »), il peut rouler jusqu'à sa valeur, puis claquer,
// avec un éclat et un reflet à l'arrivée. Temps en secondes depuis la première image du calque.

export type PastilleSerieProps = {
  lignes: {texte: string; largeur: number}[]; // largeur sans marge, calculée comme charte.py (outils/pastille.py)
  hauteur: number;
  pas: number;
  couleur: string;
  size: number;
  rot: number; // angle ASS de la première ligne ; les suivantes alternent comme charte.py
  cx: number;
  cy: number;
  marge: number;
  enveloppe: number;
  decalLigne: number;
  nombre: {ligne: number; de: number; a: number; t: number; duree: number} | null;
  fin: number;
  sortie: number;
  eclat: boolean;
  duree: number;
};

const popEnveloppe = (ms: number, fenetre: number) => {
  const b = ms + fenetre;
  if (b <= 110) return popCharte(b);
  if (ms >= 110) return popCharte(ms);
  return 1.1;
};

export const PastilleSerie: React.FC<PastilleSerieProps> = (p) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tau = frame / fps;
  const n = p.lignes.length;
  const y0 = p.cy - (p.pas * (n - 1)) / 2;
  const k = clamp01((tau - p.fin) / Math.max(0.01, p.sortie));
  const echelleSortie = 1 - 0.45 * k * k;

  const nb = p.nombre;
  const valeurA = (t: number) => (nb ? nb.de + (nb.a - nb.de) * sortieCubique((t - nb.t) / Math.max(0.01, nb.duree)) : 0);
  const arrivee = nb ? nb.t + nb.duree : undefined;
  const arrive = arrivee !== undefined && tau >= arrivee;
  const claque = arrive ? 1.2 - 0.2 * spring({frame: frame - Math.round((arrivee as number) * fps), fps, config: {damping: 10, stiffness: 240, mass: 0.6}}) : 1;

  return (
    <AbsoluteFill style={{opacity: 1 - k * k}}>
      {p.lignes.map((l, i) => {
        const debut = p.decalLigne * i;
        const ms = (tau - debut) * 1000;
        if (ms < 0) return null;
        const s = popEnveloppe(ms, p.enveloppe * 1000) * echelleSortie;
        const r = i % 2 === 0 ? p.rot : -p.rot * 0.6;
        const L = l.largeur + 2 * p.marge;
        const H = p.hauteur + 2 * p.marge;
        const cy = Math.round(y0 + i * p.pas);
        const m = nb && nb.ligne === i ? /^(\D*)(\d+)(.*)$/.exec(l.texte) : null;
        const texte = {fontFamily: POPPINS, fontWeight: 800, fontSize: p.size, lineHeight: 1, color: SERIE.encre, whiteSpace: 'pre' as const};
        return (
          <React.Fragment key={i}>
            {m && arrive && p.eclat ? (
              <div style={{position: 'absolute', left: p.cx, top: cy, transform: `rotate(${rotCss(r)}deg)`}}>
                <Eclat t={tau - (arrivee as number)} largeur={L} hauteur={H} couleurs={[SERIE.etiquette, SERIE.blanc, SERIE.couleur_1, SERIE.couleur_2]} graine={nb ? nb.a + 3 : 3} />
              </div>
            ) : null}
            <div style={{position: 'absolute', left: p.cx, top: cy, transform: `translate(-50%, -50%) rotate(${rotCss(r)}deg) scale(${s})`}}>
              <Pilule largeur={L} hauteur={H} fond={couleur(p.couleur)} reflet={m && arrive ? (tau - (arrivee as number) - 0.1) / 0.45 : -1}>
                {m ? (
                  <div style={{display: 'flex', alignItems: 'center'}}>
                    {m[1] ? <span style={texte}>{m[1]}</span> : null}
                    <div style={{transform: `scale(${claque})`}}>
                      <Odometre
                        valeur={valeurA(tau)}
                        final={nb ? nb.a : Number(m[2])}
                        size={p.size}
                        couleur={SERIE.encre}
                        police={POPPINS}
                        poids={800}
                        precedente={valeurA(tau - 1 / fps)}
                      />
                    </div>
                    {m[3] ? <span style={texte}>{m[3]}</span> : null}
                  </div>
                ) : (
                  <span style={texte}>{l.texte}</span>
                )}
              </Pilule>
            </div>
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};
