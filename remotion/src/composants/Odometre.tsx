import React from 'react';
import {AVANCE_CHIFFRE} from '../charte';

// Nombre à roues, comme un compteur kilométrique : la roue des unités tourne en continu, chaque roue
// au-dessus n'avance que pendant la retenue (quand celle d'en dessous passe de 9 à 0). Au repos, chaque
// roue montre donc un chiffre entier : 14 s'affiche 1 et 4, jamais entre deux chiffres.
// Une roue qui tourne vite reçoit un flou vertical (filtre SVG, seulement dans le sens du défilement) ;
// le haut et le bas de chaque fenêtre s'estompent, comme derrière la vitre d'un compteur.
// Les colonnes prennent la largeur du chiffre d'arrivée : au repos, l'espacement est celui du texte normal.

type Props = {
  valeur: number; // valeur continue (237,4 pendant la montée)
  precedente: number; // valeur à l'image précédente (pour le flou)
  final: number; // valeur d'arrivée : nombre de colonnes et largeur de chacune
  size: number; // corps en pixels
  couleur: string;
  police: string;
  poids: number;
};

const FLOUS = [3, 6, 10, 15];

// Position d'une roue (en chiffres, sans modulo) : unités en continu, roues supérieures pendant la retenue.
const positionRoue = (v: number, rang: number) => {
  if (rang === 0) return v;
  const p = Math.pow(10, rang);
  const base = Math.floor(v / p);
  const reste = (v - base * p) / p; // part de la roue d'en dessous, de 0 à 1
  const retenue = Math.min(1, Math.max(0, (reste - 0.9) / 0.1));
  return base + retenue;
};

export const Odometre: React.FC<Props> = ({valeur, precedente, final, size, couleur, police, poids}) => {
  const chiffres = String(Math.round(Math.abs(final))).split('');
  const n = chiffres.length;
  const h = size * 1.25; // hauteur d'une case : le chiffre au repos reste hors des zones estompées
  return (
    <div style={{display: 'flex', alignItems: 'center', height: h}}>
      <svg width={0} height={0} style={{position: 'absolute'}}>
        <defs>
          {FLOUS.map((f) => (
            <filter key={f} id={`odometre-flou-${f}`} x="-10%" y="-40%" width="120%" height="180%">
              <feGaussianBlur stdDeviation={`0 ${f}`} />
            </filter>
          ))}
        </defs>
      </svg>
      {chiffres.map((c, i) => {
        const rang = n - 1 - i; // 0 = unités
        const brut = positionRoue(valeur, rang);
        const pos = ((brut % 10) + 10) % 10;
        const avant = positionRoue(precedente, rang);
        const tours = Math.abs(brut - avant); // chiffres parcourus depuis l'image précédente
        const largeur = ((AVANCE_CHIFFRE[c] ?? 620) / 1000) * size;
        const presence = rang === 0 ? 1 : Math.min(1, Math.max(0, brut)); // pas de zéro de tête
        const ecart = tours * h * 0.07;
        const flou = ecart < 1.5 ? null : FLOUS.reduce((a, b) => (Math.abs(b - ecart) < Math.abs(a - ecart) ? b : a));
        return (
          <div
            key={i}
            style={{
              position: 'relative',
              width: largeur,
              height: h,
              clipPath: 'inset(0 -45% 0 -45%)',
              WebkitMaskImage: 'linear-gradient(to bottom, transparent 0%, #000 16%, #000 84%, transparent 100%)',
              maskImage: 'linear-gradient(to bottom, transparent 0%, #000 16%, #000 84%, transparent 100%)',
              opacity: presence * (tours > 1 ? 0.8 : 1),
              fontFamily: police,
              fontWeight: poids,
              fontSize: size,
              color: couleur,
            }}
          >
            <div
              style={{
                position: 'absolute',
                left: '50%',
                top: 0,
                transform: `translate(-50%, ${-(pos * h)}px)`,
                filter: flou ? `url(#odometre-flou-${flou})` : undefined,
              }}
            >
              {Array.from({length: 11}).map((_, d) => (
                <div key={d} style={{height: h, lineHeight: `${h}px`, textAlign: 'center'}}>
                  {d % 10}
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
};
