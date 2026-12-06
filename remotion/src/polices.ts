import {cancelRender, continueRender, delayRender, staticFile} from 'remotion';

// Polices de la série, copiées dans public/polices par outils/preparer.sh (licence OFL, fichiers de serie/polices).
const POLICES: [string, string, string, string][] = [
  ['Poppins', 'Poppins-ExtraBold.ttf', '800', 'normal'],
  ['Poppins', 'Poppins-ExtraBoldItalic.ttf', '800', 'italic'],
  ['Poppins', 'Poppins-Bold.ttf', '700', 'normal'],
  ['Poppins', 'Poppins-BoldItalic.ttf', '700', 'italic'],
  ['Poppins', 'Poppins-SemiBold.ttf', '600', 'normal'],
  ['Poppins', 'Poppins-Medium.ttf', '500', 'normal'],
  ['Anton', 'Anton-Regular.ttf', '400', 'normal'],
];

let lance = false;

// Bloque le rendu jusqu'à ce que les polices soient prêtes. Une police absente arrête le rendu :
// mieux vaut une erreur qu'une vidéo écrite dans une police de secours.
export const chargerPolices = () => {
  if (lance || typeof document === 'undefined') return;
  lance = true;
  const attente = delayRender('Polices de la série');
  Promise.all(
    POLICES.map(([famille, fichier, poids, style]) => {
      const face = new FontFace(famille, `url('${staticFile(`polices/${fichier}`)}')`, {weight: poids, style});
      return face.load().then(() => {
        document.fonts.add(face);
      });
    }),
  )
    .then(() => continueRender(attente))
    .catch((e) => cancelRender(new Error(`Polices de la série introuvables : lancer bash outils/preparer.sh (${e})`)));
};
