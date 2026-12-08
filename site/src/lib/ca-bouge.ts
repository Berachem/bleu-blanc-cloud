// Données de « Ça bouge » au build : progressions de note sur une période, à partir des fiches.
import { meta, observatoire, organisation } from "./donnees";
import { dernieresProgressions, joursAvant } from "./progressions";

/** Période affichée sur la page (jours avant la dernière campagne). */
export const PERIODE_JOURS = 90;
/** Le flux RSS remonte plus loin, pour les lecteurs qui s'abonnent tard. */
export const PERIODE_FLUX_JOURS = 365;

export function progressionsDepuis(jours: number) {
  const reference = meta().date_campagne;
  const fiches = observatoire().map((e) => organisation(e.slug));
  return dernieresProgressions(fiches, joursAvant(reference, jours));
}
