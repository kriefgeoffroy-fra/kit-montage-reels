import React from 'react';
import {aleatoire, clamp01, sortieCubique} from './anim';

// Éclat d'arrivée autour d'une pastille : un anneau qui s'ouvre et des confettis aux couleurs de la charte.
// t : secondes depuis l'arrivée (rien avant 0, rien après 0,7 s). Se place derrière la pastille, même centre, même angle.

type Props = {
  t: number;
  largeur: number;
  hauteur: number;
  couleurs: string[];
  graine?: number;
  portee?: number; // distance parcourue par les confettis au-delà du bord, en pixels
};

export const Eclat: React.FC<Props> = ({t, largeur, hauteur, couleurs, graine = 7, portee = 150}) => {
  if (t < 0 || t > 0.7) return null;
  const pa = clamp01(t / 0.42);
  const rnd = aleatoire(graine);
  const rx = largeur / 2;
  const ry = hauteur / 2;
  const n = 16;
  const pieces = Array.from({length: n}).map((_, i) => {
    const a = (2 * Math.PI * i) / n + (rnd() - 0.5) * 0.35;
    const bord = (rx * ry) / Math.sqrt(Math.pow(ry * Math.cos(a), 2) + Math.pow(rx * Math.sin(a), 2));
    const loin = portee * (0.55 + 0.6 * rnd());
    const taille = 11 + 13 * rnd();
    const carre = rnd() > 0.55;
    const tourne = (rnd() - 0.5) * 720;
    return {a, bord, loin, taille, carre, tourne, couleur: couleurs[i % couleurs.length]};
  });
  const pv = clamp01(t / 0.62);
  const avance = sortieCubique(pv);
  return (
    <div style={{position: 'absolute', left: 0, top: 0, width: 0, height: 0}}>
      <div
        style={{
          position: 'absolute',
          left: -rx,
          top: -ry,
          width: largeur,
          height: hauteur,
          borderRadius: ry,
          border: '7px solid white',
          boxSizing: 'border-box',
          transform: `scale(${1 + 0.32 * sortieCubique(pa)}, ${1 + 0.5 * sortieCubique(pa)})`,
          opacity: 0.85 * Math.pow(1 - pa, 1.4),
        }}
      />
      {pieces.map((p, i) => {
        const d = p.bord + 10 + p.loin * avance;
        const x = Math.cos(p.a) * d;
        const y = Math.sin(p.a) * d + 55 * pv * pv; // un peu de chute
        const op = pv < 0.55 ? 1 : 1 - (pv - 0.55) / 0.45;
        const s = 1 - 0.45 * pv;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: x - p.taille / 2,
              top: y - p.taille / 2,
              width: p.taille,
              height: p.carre ? p.taille * 0.62 : p.taille,
              borderRadius: p.carre ? 3 : '50%',
              background: p.couleur,
              opacity: op,
              transform: `rotate(${p.tourne * pv}deg) scale(${s})`,
            }}
          />
        );
      })}
    </div>
  );
};
