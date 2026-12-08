// Marge de progression d'une fiche : de combien le score monterait si une catégorie passait
// au niveau A (fournisseur européen). Simulation fondée sur la même formule que le scanner
// (score = 100 − somme des points perdus, avec les poids effectifs de la fiche) : les
// catégories non évaluées restent hors du calcul. Fonctions pures, testées.
import { noteDepuisScore, type NoteLettre } from "./statistiques.ts";

/** Champs utiles d'une catégorie du score (ScoreCategorie). */
export interface CategorieScore {
  categorie: string;
  evaluable: boolean;
  score?: number | null;
  points_perdus_global?: number | null;
}

export interface Piste {
  categorie: string;
  /** Points gagnés si la catégorie passait au niveau A (arrondis). */
  gain: number;
  scoreApres: number;
  noteApres: NoteLettre;
}

export interface MargeProgression {
  scoreActuel: number;
  pistes: Piste[];
  /** Plus petit nombre de pistes (les plus rentables d'abord) qui mène à la note A, ou toutes
   * si la note A n'est pas atteignable ; null si une seule piste ou si déjà au maximum. */
  cumul: { nombre: number; scoreApres: number; noteApres: NoteLettre } | null;
}

/** Gain minimal affiché : en dessous d'un point, la piste n'est pas proposée. */
export const GAIN_MINIMAL = 1;

export function margeProgression(detail: readonly CategorieScore[]): MargeProgression {
  const perdus = (c: CategorieScore) => (c.evaluable ? Math.max(0, c.points_perdus_global ?? 0) : 0);
  const exact = 100 - detail.reduce((somme, c) => somme + perdus(c), 0);
  const scoreApres = (gain: number) => Math.min(100, Math.round(exact + gain));
  const candidates = detail
    .filter((c) => perdus(c) >= GAIN_MINIMAL)
    .sort((a, b) => perdus(b) - perdus(a) || a.categorie.localeCompare(b.categorie));
  const pistes: Piste[] = candidates.map((c) => {
    const apres = scoreApres(perdus(c));
    return { categorie: c.categorie, gain: Math.round(perdus(c)), scoreApres: apres, noteApres: noteDepuisScore(apres) };
  });
  let cumul: MargeProgression["cumul"] = null;
  if (pistes.length > 1) {
    let gain = 0;
    for (let i = 0; i < candidates.length; i++) {
      gain += perdus(candidates[i]);
      const apres = scoreApres(gain);
      if (noteDepuisScore(apres) === "A" || i === candidates.length - 1) {
        // Une seule piste suffit : la ligne de cette piste le dit déjà
        if (i > 0) cumul = { nombre: i + 1, scoreApres: apres, noteApres: noteDepuisScore(apres) };
        break;
      }
    }
  }
  return { scoreActuel: Math.round(exact), pistes, cumul };
}
