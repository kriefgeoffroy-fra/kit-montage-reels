// Les deux chartes du kit, mêmes couleurs que serie/serie.json (série) et kit/charte.json (prise de parole) :
// à remplacer par les vôtres. Série : Poppins et Anton (public/polices, copiées par outils/preparer.sh).
// Prise de parole : Inter Display (police du système).

export const SERIE = {
  couleur_1: '#4ECDC4',
  couleur_2: '#FF6B6B',
  encre: '#1A1A2E',
  etiquette: '#6C5CE7',
  blanc: '#FFFFFF',
  creme: '#F5F5F0',
} as const;

export const PAROLE = {
  fond: '#15171C',
  accent: '#3EC6FF',
  tampon: '#E63946',
  papier: '#FAF7F0',
  blanc: '#FFFFFF',
} as const;

export const POPPINS = "'Poppins', sans-serif";
export const ANTON = "'Anton', sans-serif";
export const INTER_DISPLAY = "'Inter Display', 'Inter', sans-serif";

// Une couleur se donne par son nom de charte (« couleur_1 », « accent »...) ou en hexadécimal.
export const couleur = (c: string): string => {
  if (c in SERIE) return SERIE[c as keyof typeof SERIE];
  if (c in PAROLE) return PAROLE[c as keyof typeof PAROLE];
  return c;
};

// Les angles des plans du kit sont ceux de l'ASS (\frz : positif = sens inverse des aiguilles d'une montre).
// En CSS, rotate() positif tourne dans le sens des aiguilles : on inverse.
export const rotCss = (frz: number) => -frz;

// Avance des chiffres de Poppins ExtraBold, en millièmes de corps (lue dans la police) : chiffres proportionnels.
export const AVANCE_CHIFFRE: Record<string, number> = {
  '0': 657, '1': 387, '2': 569, '3': 610, '4': 691, '5': 655, '6': 635, '7': 523, '8': 653, '9': 606,
};
