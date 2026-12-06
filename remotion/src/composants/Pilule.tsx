import React from 'react';

// Pastille aux bouts ronds de la charte (fond plein, ombre portée dure de 3 px comme \shad3 de charte.py),
// avec un reflet facultatif qui la traverse une fois (reflet : de 0 à 1, rien hors de cet intervalle).

type Props = {
  largeur: number;
  hauteur: number;
  fond: string;
  reflet?: number;
  children?: React.ReactNode;
};

export const Pilule: React.FC<Props> = ({largeur, hauteur, fond, reflet = -1, children}) => (
  <div
    style={{
      position: 'relative',
      width: largeur,
      height: hauteur,
      borderRadius: hauteur / 2,
      background: fond,
      boxShadow: '3px 3px 0 rgba(0,0,0,0.31)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
    }}
  >
    {children}
    {reflet >= 0 && reflet <= 1 ? (
      <div style={{position: 'absolute', inset: 0, borderRadius: hauteur / 2, overflow: 'hidden'}}>
        <div
          style={{
            position: 'absolute',
            top: -10,
            bottom: -10,
            width: hauteur * 0.85,
            left: -hauteur + reflet * (largeur + 2 * hauteur),
            background: 'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.45) 50%, rgba(255,255,255,0) 100%)',
            transform: 'skewX(-20deg)',
          }}
        />
      </div>
    ) : null}
  </div>
);
