// Courbes d'animation partagées.

// Le pop des pastilles de la charte (charte.py) : de 40 % à 110 % en 110 ms, puis 100 % à 200 ms, en ligne droite.
// Le reprendre tel quel garde le rythme des autres pastilles de l'épisode ; c'est aussi ce qui permet
// de recouvrir exactement une ancienne pastille gravée dans une vidéo (voir Compteur, marge et avance).
export const popCharte = (ms: number): number => {
  if (ms <= 0) return 0.4;
  if (ms < 110) return 0.4 + (0.7 * ms) / 110;
  if (ms < 200) return 1.1 - (0.1 * (ms - 110)) / 90;
  return 1;
};

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

// Sortie de cubique : rapide au départ, posée à l'arrivée (celle des compteurs de la série).
export const sortieCubique = (p: number) => 1 - Math.pow(1 - clamp01(p), 3);

// Générateur pseudo-aléatoire stable (même graine, mêmes confettis à chaque rendu).
export const aleatoire = (graine: number) => {
  let s = graine >>> 0 || 1;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
};
