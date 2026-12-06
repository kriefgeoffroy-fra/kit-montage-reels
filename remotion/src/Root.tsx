import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import {CompteurSerie, CompteurSerieProps} from './compositions/CompteurSerie';
import {EssaiSelfie} from './compositions/EssaiSelfie';
import {PastilleSerie, PastilleSerieProps} from './compositions/PastilleSerie';

// La durée d'un calque vient de ses réglages (duree, en secondes).
const dureeDesReglages: CalculateMetadataFunction<CompteurSerieProps> = ({props}) => ({
  durationInFrames: Math.max(1, Math.round(props.duree * 30)),
});

const dureePastille: CalculateMetadataFunction<PastilleSerieProps> = ({props}) => ({
  durationInFrames: Math.max(1, Math.round(props.duree * 30)),
});

// Exemple affiché dans le studio : un mot avec un nombre qui roule.
const exemplePastille: PastilleSerieProps = {
  lignes: [{texte: '12 PAR GROUPE', largeur: 776}],
  hauteur: 140,
  pas: 131,
  couleur: 'couleur_2',
  size: 96,
  rot: -3,
  cx: 540,
  cy: 1130,
  marge: 0,
  enveloppe: 0,
  decalLigne: 0.07,
  nombre: {ligne: 0, t: 0, de: 0, a: 12, duree: 0.5},
  fin: 1.6,
  sortie: 0.16,
  eclat: true,
  duree: 1.8,
};

// Exemple affiché dans le studio : un compteur qui grimpe jusqu'à 250.
const exemple: CompteurSerieProps = {
  etapes: [{t: 0, de: 0, a: 250, duree: 0.8}],
  libelle: 'LIBELLÉ',
  couleurNombre: 'couleur_2',
  couleurLibelle: 'couleur_1',
  cx: 540,
  cy: 1030,
  cyLibelle: 1189,
  size: 150,
  sizeLibelle: 74,
  largeur: 381,
  hauteur: 219,
  largeurLibelle: 307,
  hauteurLibelle: 108,
  rot: -3,
  rotLibelle: 1.8,
  marge: 0,
  departLibelle: 0.08,
  enveloppe: 0,
  fin: 2.6,
  sortie: 0.16,
  eclat: true,
  duree: 3,
};

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="CompteurSerie"
      component={CompteurSerie}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={90}
      defaultProps={exemple}
      calculateMetadata={dureeDesReglages}
    />
    <Composition
      id="PastilleSerie"
      component={PastilleSerie}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={54}
      defaultProps={exemplePastille}
      calculateMetadata={dureePastille}
    />
    <Composition id="EssaiSelfie" component={EssaiSelfie} width={1080} height={1920} fps={30} durationInFrames={150} />
  </>
);
